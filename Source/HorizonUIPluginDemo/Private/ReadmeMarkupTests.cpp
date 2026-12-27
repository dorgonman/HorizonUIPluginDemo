#include "Misc/AutomationTest.h"

#if WITH_DEV_AUTOMATION_TESTS
#include "Components/SizeBox.h"
#include "Widget/Components/HorizonDialogueMsgTextBlock.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(
    FHorizonUIReadmeMarkupTest,
    "Plugin.UnitTests.HorizonUI.Demo.ReadmeMarkup",
    EAutomationTestFlags_ApplicationContextMask | EAutomationTestFlags::ProductFilter)

bool FHorizonUIReadmeMarkupTest::RunTest(const FString& Parameters)
{
    auto* Box = NewObject<USizeBox>();
    Box->SetWidthOverride(800.0f);
    Box->SetHeightOverride(300.0f);
    auto* Dialogue = NewObject<UHorizonDialogueMsgTextBlock>(Box);
    Box->AddChild(Dialogue);
    Dialogue->SetTextAndRebuildDialogueImmediately(FText::FromString(TEXT(
        "<text eventName=\"Seg1\" eventPayload=\"{&quot;A&quot;:&quot;Data1&quot;,&quot;B&quot;:&quot;Data2&quot;}\">"
        "This is simple test: </text>"
        "<img eventPayload=\"ConfirmIcon\" padding-top=\"-15\" size=\"[100, 100]\" />")), true);

    bool bFoundEvent = false;
    bool bFoundIcon = false;
    for (const FHorizonDialogueSegmentInfo& Segment : Dialogue->GetDialogueSegmentInfoList())
    {
        if (Segment.EventName.IsSet() && Segment.EventName.GetValue() == TEXT("Seg1"))
        {
            bFoundEvent = true;
            TestEqual(TEXT("Event payload is decoded JSON"), Segment.EventPayload,
                FString(TEXT("{\"A\":\"Data1\",\"B\":\"Data2\"}")));
        }
        if (Segment.EventPayload == TEXT("ConfirmIcon"))
        {
            bFoundIcon = true;
            TestTrue(TEXT("Image size parsed in both dimensions"),
                Segment.ImageSize.IsSet() && Segment.ImageSize.GetValue() == FVector2D(100, 100));
        }
    }
    TestTrue(TEXT("Event example produces a segment"), bFoundEvent);
    TestTrue(TEXT("Decorator icon example produces a segment"), bFoundIcon);
    return true;
}
#endif
