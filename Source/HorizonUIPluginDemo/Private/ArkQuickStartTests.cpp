#include "Misc/AutomationTest.h"

#if WITH_DEV_AUTOMATION_TESTS
#include "Blueprint/WidgetBlueprintLibrary.h"
#include "Blueprint/WidgetTree.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "Showcase/Common/ArkGameMode.h"
#include "Widget/Components/HorizonDialogueMsgTextBlock.h"
#include "Widgets/SWidget.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(
    FHorizonUIArkQuickStartTest,
    "Plugin.Integration.HorizonUI.ArkQuickStart",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FHorizonUIArkQuickStartTest::RunTest(const FString& Parameters)
{
    // A suite running a different map or Ark mode must not send input to that UI.
    FString Mode;
    if (!FParse::Value(FCommandLine::Get(), TEXT("ArkView="), Mode) || !Mode.Equals(TEXT("dialogue"), ESearchCase::IgnoreCase))
    {
        AddInfo(TEXT("Skipped. Run /Game/Showcase/ArkTerminal -ArkView=dialogue for the first choice."));
        return true;
    }
    TArray<UUserWidget*> Panels;
    for (const auto& Context : GEngine->GetWorldContexts())
    {
        if (Context.World() && Context.World()->IsGameWorld())
        {
            UWidgetBlueprintLibrary::GetAllWidgetsOfClass(Context.World(), Panels, UArkPanel::StaticClass(), true);
            if (Panels.Num() > 0) break;
        }
    }
    if (!TestEqual(TEXT("One live Ark panel"), Panels.Num(), 1)) return false;
    auto* Panel = Panels[0];
    TArray<UWidget*> Children;
    Panel->WidgetTree->GetAllWidgets(Children);
    for (auto* Child : Children)
    {
        auto* Message = Cast<UHorizonDialogueMsgTextBlock>(Child);
        if (!Message) continue;
        const auto Peer = Panel->GetCachedWidget();
        if (!Peer.IsValid()) break;
        const FString Start = Message->GetText().ToString();
        TestTrue(TEXT("Dialogue offers the chart"), Start.Contains(TEXT("ark://chart")));
        const FKeyEvent Choose(EKeys::One, FModifierKeysState(), 0, false, 0, 0);
        TestTrue(TEXT("First choice accepted"), Peer->OnKeyDown(Peer->GetCachedGeometry(), Choose).IsEventHandled());
        const FString Response = Message->GetText().ToString();
        TestTrue(TEXT("Chart response reached"), Response.Contains(TEXT("eastern arc")) && Response != Start);
        AddInfo(TEXT("Live Ark dialogue accepted One and displayed the eastern arc response."));
        return true;
    }
    AddError(TEXT("Launch ArkTerminal with -ArkView=dialogue to exercise its live widget"));
    return false;
}
#endif
