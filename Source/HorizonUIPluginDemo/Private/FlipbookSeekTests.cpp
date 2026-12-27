#include "Misc/AutomationTest.h"

#if WITH_DEV_AUTOMATION_TESTS
#include "PaperFlipbook.h"
#include "PaperSprite.h"
#include "Widget/Components/HorizonFlipbookWidget.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(
    FHorizonUIFlipbookSeekTest,
    "Plugin.Integration.HorizonUI.FlipbookSeek",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FHorizonUIFlipbookSeekTest::RunTest(const FString& Parameters)
{
    auto* Source = LoadObject<UPaperFlipbook>(nullptr,
        TEXT("/Game/Character/female/flipbook/female_down.female_down"));
    if (!TestNotNull(TEXT("Demo character flipbook"), Source) || Source->GetFramesPerSecond() <= 0.0f) return false;
    auto* Widget = NewObject<UHorizonFlipbookWidget>();
    Widget->SetFlipbook(Source);
    Widget->PlayAnimation();
    Widget->PauseAnimation();
    const FBox2D Initial = Widget->GetBrush().GetUVRegion();
    for (int32 Frame = 1; Frame < Source->GetNumFrames(); ++Frame)
    {
        const float Time = (Frame + 0.5f) / Source->GetFramesPerSecond();
        auto* Sprite = Source->GetSpriteAtTime(Time);
        if (!Sprite) continue;
        const auto Atlas = Sprite->GetSlateAtlasData();
        if (FVector2D(Initial.Min).Equals(FVector2D(Atlas.StartUV))) continue;
        Widget->SetCurrentAnimationDuration(Time);
        const FBox2D UV = Widget->GetBrush().GetUVRegion();
        AddInfo(FString::Printf(TEXT("Paused seek frame=%d time=%.4f UV min=(%.4f,%.4f) to (%.4f,%.4f)"),
            Frame, Time, Initial.Min.X, Initial.Min.Y, UV.Min.X, UV.Min.Y));
        TestFalse(TEXT("Paused seek leaves ticking disabled"), Widget->IsTickable());
        TestTrue(TEXT("Brush uses target sprite without a tick"),
            FVector2D(UV.Min).Equals(FVector2D(Atlas.StartUV), 0.00001) &&
            FVector2D(UV.Max).Equals(FVector2D(Atlas.StartUV + Atlas.SizeUV), 0.00001));
        return true;
    }
    AddError(TEXT("Character flipbook must contain at least two distinct sprite regions"));
    return false;
}
#endif
