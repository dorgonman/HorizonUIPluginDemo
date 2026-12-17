#include "ArkGameMode.h"

#include "Misc/CommandLine.h"
#include "Widget/Components/HorizonButton.h"
#include "Blueprint/WidgetTree.h"
#include "Brushes/SlateRoundedBoxBrush.h"
#include "Camera/CameraActor.h"
#include "Components/Button.h"
#include "Components/CanvasPanel.h"
#include "Components/CanvasPanelSlot.h"
#include "Components/Image.h"
#include "Components/ScaleBox.h"
#include "Components/SizeBox.h"
#include "Components/TextBlock.h"
#include "Engine/Texture2D.h"
#include "EngineUtils.h"
#include "GameFramework/PlayerController.h"
#include "Rendering/DrawElements.h"
#include "Styling/CoreStyle.h"
#include "Widget/Components/HorizonDialogueMsgTextBlock.h"

namespace Ark
{
    FLinearColor Ink(const TCHAR* Hex, float Alpha = 1.f)
    {
        return FLinearColor::FromSRGBColor(FColor::FromHex(Hex)).CopyWithNewOpacity(Alpha);
    }

    const FLinearColor Gold = Ink(TEXT("C9A45C"));
    const FLinearColor Pearl = Ink(TEXT("E8E4D8"));
    const FLinearColor Cyan = Ink(TEXT("7FD4E6"));
    const FLinearColor Night = Ink(TEXT("0B1026"));
    const FLinearColor Card = Ink(TEXT("121A38"), .85f);
}

AArkGameMode::AArkGameMode()
{
    DefaultPawnClass = nullptr;
    HUDClass = nullptr;
}

void AArkGameMode::BeginPlay()
{
    Super::BeginPlay();
    APlayerController* PC = GetWorld()->GetFirstPlayerController();
    if (!PC || !PC->IsLocalController()) return;

    // A single iterator step; the old for+break form trips
    // -Wunreachable-code-loop-increment on Apple clang.
    TActorIterator<ACameraActor> Camera(GetWorld());
    if (Camera)
    {
        PC->SetViewTarget(*Camera);
    }
    UArkPanel* Panel = CreateWidget<UArkPanel>(PC, UArkPanel::StaticClass());
    Panel->AddToViewport();
    PC->SetShowMouseCursor(true);
    PC->SetInputMode(FInputModeGameAndUI().SetWidgetToFocus(Panel->TakeWidget()).SetHideCursorDuringCapture(false));
    UE_LOG(LogTemp, Display, TEXT("ARK_READY %s"), *GetWorld()->GetMapName());
}

int32 UArkChart::NativePaint(const FPaintArgs& Args, const FGeometry& Geometry, const FSlateRect& Clip,
    FSlateWindowElementList& List, int32 Layer, const FWidgetStyle& Style, bool bEnabled) const
{
    using namespace Ark;
    using V = FVector2f;
    const auto Paint = Geometry.ToPaintGeometry();
    auto Trace = [&](const TArray<V>& Points, FLinearColor Color, float Width = 1.f)
    {
        FSlateDrawElement::MakeLines(List, Layer, Paint, Points, ESlateDrawEffect::None, Color, true, Width);
    };
    auto Arc = [&](V Center, V Radius, float Start, float Sweep, FLinearColor Color, float Width = 1.f)
    {
        TArray<V> Points;
        for (int32 I = 0; I <= 160; ++I)
        {
            const float A = Start + Sweep * I / 160.f;
            Points.Add(Center + V(FMath::Cos(A) * Radius.X, FMath::Sin(A) * Radius.Y));
        }
        Trace(Points, Color, Width);
    };
    auto Star = [&](V P, float Size, FLinearColor Color)
    {
        Trace({P - V(Size,0), P + V(Size,0)}, Color, 1.5f);
        Trace({P - V(0,Size*1.45f), P + V(0,Size*1.45f)}, Color, 1.5f);
        Arc(P, V(2.4f,2.4f), 0, 2*PI, Color, 2);
    };
    auto Chain = [&](const TArray<V>& Nodes)
    {
        for (int32 I = 0; I < Nodes.Num(); ++I)
        {
            Star(Nodes[I], I % 2 ? 4 : 7, Pearl.CopyWithNewOpacity(.85f));
            if (I == 0) continue;
            const V Delta = Nodes[I] - Nodes[I-1];
            const V Unit = Delta.GetSafeNormal();
            for (float D = 9; D + 6 < Delta.Size() - 5; D += 12)
            {
                const V P = Nodes[I-1] + Unit * D;
                Trace({P,P+Unit*6}, Cyan.CopyWithNewOpacity(.46f));
            }
        }
    };
    Chain({{42,382},{151,310},{206,168},{347,214},{463,153}});
    Chain({{704,246},{795,277},{940,163},{1023,195},{1176,104},{1274,162}});
    Chain({{1530,155},{1612,222},{1742,186},{1870,328},{1815,439}});
    FString View;
    FParse::Value(FCommandLine::Get(), TEXT("ArkView="), View);
    const bool bTerminal = GetWorld()->GetMapName().EndsWith(TEXT("ArkTerminal"));
    const V Center = View == TEXT("terminal") ? V(1560,534) : V(388,515);
    for (float R : {255.f,266.f,315.f})
    {
        Arc(Center,V(R,R),0,2*PI,Gold.CopyWithNewOpacity(R==266 ? .44f : .18f));
    }
    for (int32 I=0; I<120; ++I)
    {
        const float A = I*PI/60;
        const V U(FMath::Cos(A), FMath::Sin(A));
        Trace({Center+U*266,Center+U*(I%5==0?279.f:270.f)},Gold.CopyWithNewOpacity(.52f));
    }
    Arc(Center,V(288,288),-.83f,1.3f,Gold.CopyWithNewOpacity(.65f),1.5f);
    Arc(Center,V(288,288),2.34f,1.3f,Gold.CopyWithNewOpacity(.65f),1.5f);
    Star(Center-V(0,266),10,Gold);
    if (bTerminal && View != TEXT("decision"))
    {
        const V Ground = View == TEXT("terminal") ? V(1528,908) : V(443,1020);
        for (int32 I = 1; I <= 28; ++I)
        {
            const float R = I * 6.f;
            Arc(Ground,V(R,R*.21f),0,2*PI,Night.CopyWithNewOpacity(.9f-I*.03f),6.f);
        }
        for (float R : {207.f,218.f,253.f})
            Arc(Ground,V(R,R*.21f),0,2*PI,Gold.CopyWithNewOpacity(R==218 ? 1.f : .55f),2);
    }
    else if (!bTerminal)
    {
        Arc(Center,V(246,82),0,2*PI,Cyan.CopyWithNewOpacity(.34f));
        Arc(Center,V(90,247),0,2*PI,Cyan.CopyWithNewOpacity(.3f));
        Chain({{756,406},{859,476},{981,367},{1055,396},{1124,286}});
        Arc(V(981,367),V(26,26),0,2*PI,Gold,.9f);
        Star(V(981,367),15,Gold);
    }
    return Layer;
}

void UArkPanel::Place(UWidget* Widget, float X, float Y, float W, float H)
{
    UCanvasPanelSlot* SlotOnStage = Stage->AddChildToCanvas(Widget);
    SlotOnStage->SetPosition(FVector2D(X,Y));
    SlotOnStage->SetSize(FVector2D(W,H));
}

UTextBlock* UArkPanel::Label(const FString& Text, int32 Size, FLinearColor Color, float X, float Y,
    float W, int32 Spacing, FName Face)
{
    UTextBlock* Block = WidgetTree->ConstructWidget<UTextBlock>();
    FSlateFontInfo Font = FCoreStyle::GetDefaultFontStyle(Face,Size);
    Font.LetterSpacing = Spacing;
    Block->SetFont(Font);
    Block->SetColorAndOpacity(Color);
    Block->SetText(FText::FromString(Text));
    Block->SetVisibility(ESlateVisibility::HitTestInvisible);
    Place(Block,X,Y,W,Size*2.1f);
    return Block;
}

UButton* UArkPanel::Choice(const FString& Text, float X, float Y, float Width, bool bPrimary)
{
    using namespace Ark;
    UButton* Button = WidgetTree->ConstructWidget<UButton>();
    FButtonStyle Look;
    const FLinearColor Fill = bPrimary ? Ink(TEXT("D84A3A")) : Night;
    Look.SetNormal(FSlateRoundedBoxBrush(Fill,12.f,Gold.CopyWithNewOpacity(bPrimary ? 1.f : .45f),bPrimary ? 2.f : 1.f));
    Look.SetHovered(FSlateRoundedBoxBrush(Fill*1.16f,12.f,Gold,2.f));
    Look.SetPressed(FSlateRoundedBoxBrush(Fill*.75f,12.f,Gold,2.f));
    Button->SetStyle(Look);
    UTextBlock* Caption = WidgetTree->ConstructWidget<UTextBlock>();
    Caption->SetFont(FCoreStyle::GetDefaultFontStyle(TEXT("Bold"),20));
    Caption->SetColorAndOpacity(Pearl);
    Caption->SetText(FText::FromString(Text));
    Button->AddChild(Caption);
    Place(Button,X,Y,Width,74);
    return Button;
}

UImage* UArkPanel::Portrait(bool bNavigator, float Center, float Top, float Height, UCanvasPanel* Crop)
{
    const TCHAR* Path = bNavigator ? TEXT("/Game/Showcase/Common/T_Navigator.T_Navigator")
                                   : TEXT("/Game/Showcase/Common/T_Engineer.T_Engineer");
    UTexture2D* Texture = LoadObject<UTexture2D>(nullptr,Path);
    UImage* Image = WidgetTree->ConstructWidget<UImage>();
    if (!ensure(Texture)) return Image;
    // The asynchronous texture resource may still report a square placeholder on the first tick.
    const float Width = Height * (bNavigator ? 1120.f / 2180.f : 1048.f / 2139.f);
    Image->SetBrushFromTexture(Texture);
    Image->SetVisibility(ESlateVisibility::HitTestInvisible);
    UCanvasPanelSlot* Frame = (Crop ? Crop : Stage.Get())->AddChildToCanvas(Image);
    Frame->SetPosition(FVector2D(Center-Width*.5f,Top));
    Frame->SetSize(FVector2D(Width,Height));
    return Image;
}

UButton* UArkPanel::Course(const FString& Title, const FString& Detail, int32 Index, float X, float Y, float Width)
{
    using namespace Ark;
    const bool bSelected = Index == 1;
    const float Height = Detail.IsEmpty() ? 96 : 136;
    const FLinearColor Fill = bSelected ? Ink(TEXT("233154")) : Ink(TEXT("101934"),.97f);
    UButton* Button = WidgetTree->ConstructWidget<UButton>();
    FButtonStyle Style;
    Style.SetNormal(FSlateRoundedBoxBrush(Fill,16.f,bSelected ? Ink(TEXT("E8C580")) : Gold,bSelected ? 3.f : 1.f));
    Style.SetHovered(FSlateRoundedBoxBrush(Ink(TEXT("293B61")),16.f,Pearl,2.f));
    Style.SetPressed(FSlateRoundedBoxBrush(Night,16.f,Gold,2.f));
    Button->SetStyle(Style);
    Place(Button,X,Y,Width,Height);
    Label(FString::Printf(TEXT("0%d"),Index),17,Gold,X+32,Y+Height/2-14,80,115,TEXT("Bold"));
    Label(Title,23,bSelected ? Ink(TEXT("F4D18A")) : Pearl,X+104,Y+(Detail.IsEmpty()?29:21),
        Width-145,5,TEXT("Bold"));
    if (!Detail.IsEmpty()) Label(Detail,19,Ink(TEXT("C5D6E4")),X+104,Y+73,Width-126);
    Label(bSelected ? TEXT("★") : TEXT("›"),22,bSelected ? Gold : Cyan,X+Width-57,Y+Height/2-19,48);
    return Button;
}


void UArkPanel::NativeOnInitialized()
{
    using namespace Ark;
    Super::NativeOnInitialized();
    SetIsFocusable(true);
    SetVisibility(ESlateVisibility::Visible);
    UScaleBox* Fit = WidgetTree->ConstructWidget<UScaleBox>();
    WidgetTree->RootWidget = Fit;
    Fit->SetStretch(EStretch::ScaleToFit);
    USizeBox* Frame = WidgetTree->ConstructWidget<USizeBox>();
    Frame->SetWidthOverride(1920);
    Frame->SetHeightOverride(1080);
    Fit->AddChild(Frame);
    Stage = WidgetTree->ConstructWidget<UCanvasPanel>();
    Frame->AddChild(Stage);
    UArkChart* Chart = CreateWidget<UArkChart>(GetOwningPlayer(),UArkChart::StaticClass());
    Chart->SetVisibility(ESlateVisibility::HitTestInvisible);
    Place(Chart,0,0,1920,1080);
    auto Box = [&](float X,float Y,float W,float H,FLinearColor Fill,float Radius=0.f,float Border=0.f)
    {
        UImage* Shape = WidgetTree->ConstructWidget<UImage>();
        Shape->SetBrush(FSlateRoundedBoxBrush(Fill,Radius,Gold,Border));
        Shape->SetVisibility(ESlateVisibility::HitTestInvisible);
        Place(Shape,X,Y,W,H);
        return Shape;
    };
    FParse::Value(FCommandLine::Get(), TEXT("ArkView="), View);
    Box(88,78,44,2,Gold);
    Message = WidgetTree->ConstructWidget<UHorizonDialogueMsgTextBlock>();
    Message->bIsRichText = true;
    Message->bIsDialogueMsgText = true;
    Message->bIsAutoNextDialogueMsgPage = false;
    Message->DialogueMsgSpeed = .027f;
    Message->ColorAndOpacity = Pearl;
    Message->Font = FCoreStyle::GetDefaultFontStyle(TEXT("Regular"),28);
    Message->LineMargin = FMargin(0,12,0,9);
    Message->SetVisibility(ESlateVisibility::SelfHitTestInvisible);
    Label(TEXT("KANOHORIZONIA  ·  HORIZON UI"),15,Pearl,153,64,820,260,TEXT("Medium"));
    if (View == TEXT("terminal"))
    {
        Left = Portrait(true,1540,178,740);
        Left->SetRenderScale(FVector2D(-1,1));
        Box(90,147,1190,822,Ink(TEXT("111A38"),.96f),24,1);
        Label(TEXT("ARK OBSERVATORY  /  TERMINAL"),14,Cyan,154,198,850,206,TEXT("Medium"));
        Label(TEXT("Star Chart Terminal"),36,Pearl,151,238,1040,0,TEXT("Bold"));
        Box(154,330,1062,78,Night,13,1);
        Label(TEXT("★"),22,Gold,183,349,48);
        Label(TEXT("Search constellations…"),20,Ink(TEXT("B4C5D9")),236,352,884);
        const TCHAR* Names[] = {TEXT("Seikyu"),TEXT("Cygnus Drift"),TEXT("Orion Shoals"),TEXT("Lyra Deep")};
        const TCHAR* Data[] = {TEXT("RA 06h 45m  ·  3.2 ly"),TEXT("RA 20h 41m  ·  8.7 ly"),
            TEXT("RA 05h 35m  ·  5.4 ly"),TEXT("RA 18h 37m  ·  12.6 ly")};
        const TCHAR* Status[] = {TEXT("Route open"),TEXT("Charted"),TEXT("Caution"),TEXT("Uncharted")};
        const FLinearColor Muted = Ink(TEXT("BDCCDD"));
        for (int32 I = 0; I < 4; ++I)
        {
            const float Y = 439+I*104;
            const FLinearColor Accent = I == 0 ? Cyan : (I == 2 ? Ink(TEXT("FFB172")) : Muted);
            Box(154,Y+97,1062,1,Gold.CopyWithNewOpacity(.38f));
            Label(I == 0 ? TEXT("★") : TEXT("·"),20,I == 0 ? Gold : Muted,180,Y+30,46);
            Label(Names[I],22,I == 0 ? Gold : Pearl,234,Y+28,330,0,TEXT("Medium"));
            if (I == 0) Box(234,Y+65,86,2,Gold);
            Label(Data[I],18,Muted,594,Y+33,366);
            Box(998,Y+20,212,54,Accent.CopyWithNewOpacity(.12f),27);
            Label(Status[I],17,Accent,998,Y+32,212,0,TEXT("Medium"))->SetJustification(ETextJustify::Center);
        }
        Label(TEXT("Rich text · hyperlinks · inline icons — Horizon UI"),16,Cyan,156,888,1010,44);
        return;
    }
    if (View == TEXT("decision"))
    {
        Left = Portrait(true,330,115,2070);
        Box(785,136,1068,837,Ink(TEXT("0C142F"),.89f),26,1);
        Label(TEXT("ARK OBSERVATORY  /  DECISION"),14,Cyan,845,199,570,180,TEXT("Medium"));
        Box(1414,184,377,54,Ink(TEXT("852F30")),13);
        Label(TEXT("ORION SHOALS · DRIFT +12%"),15,Pearl,1476,197,340,42,TEXT("Bold"));
        Box(1435,198,3,28,Pearl)->SetRenderTransformAngle(30);
        Box(1449,198,3,28,Pearl)->SetRenderTransformAngle(-30);
        Box(1429,223,29,3,Pearl);
        Box(1442,208,3,7,Pearl);
        Box(1442,217,3,3,Pearl);
        Label(TEXT("The drift is shifting."),38,Pearl,842,260,940,0,TEXT("Bold"));
        Speaker = Label(TEXT(""),21,Pearl,846,345,974);
        Box(832,430,968,152,Gold.CopyWithNewOpacity(.16f),22);
        First = Course(TEXT("Ride the gold current"),TEXT("Fastest route. Narrow margin."),1,840,438,952);
        Second = Course(TEXT("Thread the shoals"),TEXT("Slow, precise, hands on the chart."),2,850,603,942);
        Third = Course(TEXT("Hold position and rescan"),TEXT("Safe. Costs us a day of starlight."),3,850,762,942);
    }
    else
    {
        Left = Portrait(true,428,102,936);
        Box(718,288,1096,509,Card,26,1);
        Box(784,431,964,1,Gold.CopyWithNewOpacity(.42f));
        Label(TEXT("ARK OBSERVATORY    /    01"),14,Cyan,789,334,630,230,TEXT("Medium"));
        Speaker = Label(TEXT("Navigator"),33,Gold,785,366,725,8,TEXT("Bold"));
        Message->DefaultButtonStyleWidgetClass = UHorizonButton::StaticClass();
        Message->OnHypertextClickedDelegateNative.AddWeakLambda(this,[this](const FHorizonDialogueHypertextResult&)
        {
            ChooseFirst();
        });
        Place(Message,787,469,978,186);
        Underline = Box(0,0,0,2,Gold);
        First = Choice(TEXT("View star map"),788,664,394,true);
        Second = Choice(TEXT("Resupply first"),1210,669,394,false);
    }

    First->OnClicked.AddDynamic(this,&UArkPanel::ChooseFirst);
    Second->OnClicked.AddDynamic(this,&UArkPanel::ChooseSecond);
    if (Third) Third->OnClicked.AddDynamic(this,&UArkPanel::ChooseThird);
    ShowPage(0);
}

FReply UArkPanel::NativeOnKeyDown(const FGeometry& Geometry, const FKeyEvent& Event)
{
    if (!First) return Super::NativeOnKeyDown(Geometry, Event);
    const FKey Key = Event.GetKey();
    if (Key == EKeys::SpaceBar || Key == EKeys::Enter) Advance();
    else if (Key == EKeys::One) ChooseFirst();
    else if (Key == EKeys::Two) ChooseSecond();
    else if (Key == EKeys::Three && Third) ChooseThird();
    else return Super::NativeOnKeyDown(Geometry, Event);
    return FReply::Handled();
}

FReply UArkPanel::NativeOnMouseButtonDown(const FGeometry& Geometry, const FPointerEvent& Event)
{
    if (!First || Event.GetEffectingButton() != EKeys::LeftMouseButton)
        return Super::NativeOnMouseButtonDown(Geometry, Event);
    Advance();
    return FReply::Handled();
}

void UArkPanel::NativeTick(const FGeometry& Geometry, float Delta)
{
    Super::NativeTick(Geometry, Delta);
    if (!First) return;
    Age += Delta;
    for (UButton* Button : {First.Get(), Second.Get(), Third.Get()})
    {
        if (Button) Button->SetRenderTranslation(FVector2D(0,Button->IsHovered() ? -5 : 0));
    }
    if (Third) return;
    Underline->SetVisibility(ESlateVisibility::Collapsed);
    if (Page == 0 && Message->IsDialogueMsgPageEnd())
    {
        for (const auto& Line : Message->GetDialogueLineInfoList())
        {
            for (const auto& Block : Line.DialogueBlockInfoList)
            {
                if (Block.MsgText != TEXT("star map")) continue;
                if (UButton* Link = Cast<UButton>(Block.WidgetBackgroundWeakPtr.Get()))
                {
                    Link->SetBackgroundColor(FLinearColor::Transparent);
                }
                if (UWidget* Word = Block.WidgetWeakPtr.Get())
                {
                    auto* Anchor = CastChecked<UCanvasPanelSlot>(Word->Slot);
                    auto* Rule = CastChecked<UCanvasPanelSlot>(Underline->Slot);
                    Rule->SetPosition(FVector2D(787,469)+Anchor->GetPosition()+FVector2D(0,Block.BlockSize.Y-3));
                    Rule->SetSize(FVector2D(Block.BlockSize.X,2));
                    Underline->SetVisibility(ESlateVisibility::HitTestInvisible);
                }
            }
        }
    }

}

void UArkPanel::ShowPage(int32 Index)
{
    Page = Index;
    if (Third)
    {
        const TCHAR* Courses[] = {
            TEXT("Three courses, Captain. Only one keeps us clear of the shoals."),
            TEXT("Gold current selected. Watch the margin, Captain."),
            TEXT("Taking manual control. Keep the shoals to port."),
            TEXT("Holding position. The next scan begins at dawn.")
        };
        Speaker->SetText(FText::FromString(Courses[Page]));
        UE_LOG(LogTemp,Display,TEXT("ARK_PAGE %d"),Page);
        return;
    }
    const TCHAR* Lines[] = {
        TEXT("<text>Captain, the route to&nbsp;</text><text color=\"96601BFF\" ruby.text=\"せいきゅう\" ")
        TEXT("ruby.fontSize=\"14\" ruby.color=\"36A8CAFF\">Seikyu</text><text>&nbsp;is open&nbsp;</text><text color=\"96601BFF\">★</text><text>.</text><br/>")
        TEXT("<text>View the&nbsp;</text><text href=\"ark://chart\" color=\"96601BFF\" hoveredColor=\"E8C580FF\">star map</text>")
        TEXT("<text>&nbsp;or&nbsp;</text><text color=\"36A8CAFF\">resupply</text><text>&nbsp;first?</text>"),
        TEXT("<text>Seikyu is marked on the eastern arc.</text><br/><text>The next launch window opens at dawn.</text>"),
        TEXT("<text>Supplies are aboard, Captain.</text><br/><text>We have enough fuel to reach Seikyu.</text>")
    };
    Message->SetTextAndRebuildDialogue(FText::FromString(Lines[Page]),true);
    Message->StartDialogue();
    UE_LOG(LogTemp,Display,TEXT("ARK_PAGE %d"),Page);
}

void UArkPanel::Advance()
{
    if (Third) { ShowPage(0); return; }
    if (!Message->IsDialogueMsgPageEnd())
    {
        Message->SkipDialogue();
        UE_LOG(LogTemp, Display, TEXT("ARK_SKIP %d"), Page);
    }
    else if (Page != 0) ShowPage(0);
}

void UArkPanel::ChooseFirst() { ShowPage(1); }
void UArkPanel::ChooseSecond() { ShowPage(2); }

void UArkPanel::ChooseThird() { ShowPage(3); }
