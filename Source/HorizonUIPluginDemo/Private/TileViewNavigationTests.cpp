#include "Misc/AutomationTest.h"

#if WITH_DEV_AUTOMATION_TESTS
#include "Blueprint/WidgetTree.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "Framework/Application/SlateApplication.h"
#include "GameFramework/PlayerController.h"
#include "Misc/ScopeExit.h"
#include "UObject/UnrealType.h"
#include "Widget/Blueprint/HorizonButtonUserWidget.h"
#include "Widget/Blueprint/HorizonListViewItemWidget.h"
#include "Widget/Components/HorizonTileView.h"
#include "Widgets/SNullWidget.h"
#include "Widgets/SVirtualWindow.h"
#include "Widgets/Views/STableViewBase.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(
    FHorizonUITileViewNavigationTest,
    "Plugin.Integration.HorizonUI.TileViewNavigation",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FHorizonUITileViewNavigationTest::RunTest(const FString& Parameters)
{
    APlayerController* Player = nullptr;
    for (const auto& Context : GEngine->GetWorldContexts())
    {
        if (Context.World() && Context.World()->IsGameWorld())
        {
            Player = Context.World()->GetFirstPlayerController();
            if (Player && Player->IsLocalController()) break;
        }
    }
    auto* RowClass = LoadClass<UHorizonListViewItemWidget>(nullptr,
        TEXT("/Game/UMG/TileView/WBP_ListViewItemWidget.WBP_ListViewItemWidget_C"));
    auto* ItemClass = LoadClass<UHorizonListViewItemObject>(nullptr,
        TEXT("/Game/UMG/TileView/BP_ListViewItemObject.BP_ListViewItemObject_C"));
    auto* EntryClass = FindFProperty<FClassProperty>(UListViewBase::StaticClass(), TEXT("EntryWidgetClass"));
    if (!Player || !Player->IsLocalController() || !RowClass || !ItemClass || !EntryClass)
    {
        AddError(TEXT("The demo TileView fixtures and a local player are required"));
        return false;
    }
    const FVector2D Size(400.0f, 280.0f);
    auto& App = FSlateApplication::Get();
    const auto Window = SNew(SVirtualWindow).Size(Size);
    Window->SetIsFocusable(true);
    App.RegisterVirtualWindow(Window);
    const auto PreviousFocus = App.GetKeyboardFocusedWidget();
    ON_SCOPE_EXIT
    {
        App.UnregisterVirtualWindow(Window);
        if (PreviousFocus.IsValid()) App.SetKeyboardFocus(PreviousFocus);
        else App.ClearKeyboardFocus(EFocusCause::Cleared);
    };
    for (const auto Policy : {EHorizonTileViewRefreshBehavior::ScrollToTop,
                              EHorizonTileViewRefreshBehavior::ScrollToBottom})
    {
        auto* Host = CreateWidget<UHorizonButtonUserWidget>(Player, UHorizonButtonUserWidget::StaticClass());
        auto* View = Host->WidgetTree->ConstructWidget<UHorizonTileView>();
        Host->WidgetTree->RootWidget = View;
        // Set the same entry class as WBP_TileViewTestHUD without changing its template.
        EntryClass->SetObjectPropertyValue_InContainer(View, RowClass);
        View->RefreshBehavior = Policy;
        for (int32 Index = 0; Index < 80; ++Index)
        {
            View->AddItem(NewObject<UHorizonListViewItemObject>(View, ItemClass));
        }
        const auto Table = StaticCastSharedRef<STableViewBase>(View->TakeWidget());
        Window->SetContent(Table);
        const auto Geometry = FGeometry::MakeRoot(Size, FSlateLayoutTransform());
        auto Refresh = [&]()
        {
            Table->SetIsScrollAnimationEnabled(false);
            for (int32 Frame = 0; Frame < 6; ++Frame)
            {
                Table->SlatePrepass(1.0f);
                Table->Tick(Geometry, FPlatformTime::Seconds(), 1.0f / 60.0f);
                if (View->IsTickable()) View->Tick(1.0f / 60.0f);
            }
        };
        auto Trace = [&](const TCHAR* Phase, int32 Requested)
        {
            auto* Selected = View->GetSelectedItem();
            auto* Entry = View->GetEntryWidgetFromItem(Selected);
            AddInfo(FString::Printf(TEXT("phase=%s policy=%d offset=%.3f requested=%d selected=%d focus=%d tick=%d visible=%d"),
                Phase, int32(Policy), View->GetScrollOffset(), Requested, View->GetIndexForItem(Selected),
                int32(Entry && (Entry->HasAnyUserFocus() || Entry->HasUserFocusedDescendants(Player))),
                int32(View->IsTickable()), View->GetDisplayedEntryWidgets().Num()));
        };
        Refresh();
        Trace(TEXT("rebuild"), INDEX_NONE);
        if (Policy == EHorizonTileViewRefreshBehavior::ScrollToTop)
        {
            TestTrue(TEXT("Top policy"), FMath::IsNearlyZero(View->GetScrollOffset()));
        }
        else
        {
            TestTrue(TEXT("Bottom policy exposes last item"), View->GetEntryWidgetFromItem(View->GetItemAt(79)) != nullptr);
        }
        View->SetScrollOffset(30.0f);
        Refresh();
        const float Offset = View->GetScrollOffset();
        Trace(TEXT("middle"), INDEX_NONE);
        TestTrue(TEXT("Scrolled to the middle"), Offset > 0.0f && Offset < 60.0f);
        View->SynchronizeProperties();
        Refresh();
        Trace(TEXT("appearance"), INDEX_NONE);
        TestEqual(TEXT("Appearance refresh preserves viewport"), View->GetScrollOffset(), Offset, 0.01f);
        TestNull(TEXT("Last item initially virtualized"), View->GetEntryWidgetFromItem(View->GetItemAt(79)));
        for (int32 Index : {79, 1, 79})
        {
            View->NavigateToAndSelectIndex(Index);
            Refresh();
            Trace(TEXT("navigate"), Index);
            TestFalse(TEXT("Selection settled"), View->IsTickable());
            TestTrue(TEXT("Correct offscreen item selected"), View->GetSelectedItem() == View->GetItemAt(Index));
            auto* Entry = View->GetEntryWidgetFromItem(View->GetItemAt(Index));
            if (!TestNotNull(TEXT("Selected entry materialized"), Entry)) return false;
            TestTrue(TEXT("Focus follows recycled entries"),
                Entry->HasAnyUserFocus() || Entry->HasUserFocusedDescendants(Player));
        }
        View->NavigateToAndSelectIndex(1000);
        Trace(TEXT("invalid"), 1000);
        TestFalse(TEXT("Invalid request stops"), View->IsTickable());
        View->NavigateToAndSelectIndex(79);
        View->RemoveItemAndKeepSelectedIndex(View->GetItemAt(79));
        Refresh();
        Trace(TEXT("delete-last"), 79);
        TestFalse(TEXT("Removed target stops"), View->IsTickable());
        View->NavigateToAndSelectIndex(2);
        View->ClearListItems();
        Refresh();
        Trace(TEXT("clear"), 2);
        TestFalse(TEXT("Cleared list stops"), View->IsTickable());
        Window->SetContent(SNullWidget::NullWidget);
    }
    return true;
}
#endif
