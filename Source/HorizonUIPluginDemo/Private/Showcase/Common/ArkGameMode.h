#pragma once

#include "CoreMinimal.h"
#include "Blueprint/UserWidget.h"
#include "GameFramework/GameModeBase.h"
#include "ArkGameMode.generated.h"

class UHorizonDialogueMsgTextBlock;
class UCanvasPanel;
class UImage;
class UTextBlock;
class UButton;

/** Local to the showcase level. No project-wide startup hooks. */
UCLASS()
class AArkGameMode : public AGameModeBase
{
    GENERATED_BODY()

public:
    AArkGameMode();
    virtual void BeginPlay() override;
};

UCLASS()
class UArkChart : public UUserWidget
{
    GENERATED_BODY()

public:
    virtual int32 NativePaint(const FPaintArgs& Args, const FGeometry& Geometry, const FSlateRect& Clip,
        FSlateWindowElementList& List, int32 Layer, const FWidgetStyle& Style, bool bEnabled) const override;
};

UCLASS()
class UArkPanel : public UUserWidget
{
    GENERATED_BODY()

protected:
    virtual void NativeOnInitialized() override;
    virtual void NativeTick(const FGeometry& Geometry, float Delta) override;
    virtual FReply NativeOnKeyDown(const FGeometry& Geometry, const FKeyEvent& Event) override;
    virtual FReply NativeOnMouseButtonDown(const FGeometry& Geometry, const FPointerEvent& Event) override;

private:
    UPROPERTY(Transient)
    TObjectPtr<UCanvasPanel> Stage;
    UPROPERTY(Transient)
    TObjectPtr<UHorizonDialogueMsgTextBlock> Message;
    UPROPERTY(Transient)
    TObjectPtr<UTextBlock> Speaker;
    UPROPERTY(Transient)
    TObjectPtr<UImage> Left;
    UPROPERTY(Transient)
    TObjectPtr<UImage> Right;
    UPROPERTY(Transient)
    TObjectPtr<UButton> First;
    UPROPERTY(Transient)
    TObjectPtr<UButton> Second;
    UPROPERTY(Transient)
    TObjectPtr<UImage> Underline;

    UPROPERTY(Transient)
    TObjectPtr<UButton> Third;

    FString View;
    UImage* Portrait(bool bNavigator, float Center, float Top, float Height, UCanvasPanel* Crop = nullptr);
    UButton* Course(const FString& Title, const FString& Detail, int32 Index, float X, float Y, float Width);
    UFUNCTION()
    void ChooseThird();

    int32 Page = 0;
    float Age = 0;
    void Place(UWidget* Widget, float X, float Y, float W, float H);
    UTextBlock* Label(const FString& Text, int32 Size, FLinearColor Color, float X, float Y, float W,
        int32 Spacing = 0, FName Face = TEXT("Regular"));
    UButton* Choice(const FString& Text, float X, float Y, float Width, bool bPrimary);
    void ShowPage(int32 Index);
    void Advance();
    UFUNCTION()
    void ChooseFirst();
    UFUNCTION()
    void ChooseSecond();
};
