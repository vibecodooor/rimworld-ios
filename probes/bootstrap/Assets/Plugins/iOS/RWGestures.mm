// Trackpad/mouse gestures Unity's legacy input doesn't surface on iPadOS:
// two-finger scroll and trackpad pinch. Accumulated here, drained by TouchInput.cs.
// Also: real-time hardware-keyboard state for camera keys (GCKeyboard), since Unity only
// sees iOS key presses through text input (initial delay, then repeat).
// Needs Info.plist UIApplicationSupportsIndirectInputEvents=YES (repatch_ios.sh).
#import <UIKit/UIKit.h>
#import <GameController/GameController.h>

extern UIViewController* UnityGetGLViewController();

static float gScrollY = 0.f;
static float gPinch = 1.f;

@interface RWGestureHandler : NSObject <UIGestureRecognizerDelegate>
@end

@implementation RWGestureHandler
- (void)onScroll:(UIPanGestureRecognizer*)g
{
    CGPoint t = [g translationInView:g.view];
    gScrollY += t.y;
    [g setTranslation:CGPointZero inView:g.view];
}
- (void)onPinch:(UIPinchGestureRecognizer*)g
{
    if (g.scale > 0.f) gPinch *= g.scale;
    g.scale = 1.f;
}
- (BOOL)gestureRecognizer:(UIGestureRecognizer*)a shouldRecognizeSimultaneouslyWithGestureRecognizer:(UIGestureRecognizer*)b
{
    return YES;
}
@end

static RWGestureHandler* gHandler = nil;

extern "C" bool RWGestures_Install()
{
    if (gHandler != nil) return true;
    UIView* view = UnityGetGLViewController().view;
    if (view == nil) return false;
    gHandler = [RWGestureHandler new];

    // Scroll only (no touches): trackpad two-finger scroll and mouse wheel.
    UIPanGestureRecognizer* scroll = [[UIPanGestureRecognizer alloc] initWithTarget:gHandler action:@selector(onScroll:)];
    scroll.allowedScrollTypesMask = UIScrollTypeMaskAll;
    scroll.maximumNumberOfTouches = 0;
    scroll.cancelsTouchesInView = NO;
    scroll.delegate = gHandler;
    [view addGestureRecognizer:scroll];

    // Trackpad pinch only; finger pinch stays with TouchInput.cs.
    UIPinchGestureRecognizer* pinch = [[UIPinchGestureRecognizer alloc] initWithTarget:gHandler action:@selector(onPinch:)];
    pinch.allowedTouchTypes = @[ @(UITouchTypeIndirectPointer) ];
    pinch.cancelsTouchesInView = NO;
    pinch.delegate = gHandler;
    [view addGestureRecognizer:pinch];
    return true;
}

extern "C" float RWGestures_TakeScrollY()
{
    float v = gScrollY;
    gScrollY = 0.f;
    return v;
}

extern "C" float RWGestures_TakePinch()
{
    float v = gPinch;
    gPinch = 1.f;
    return v;
}

// Bitmask of held camera keys: W=1 A=2 S=4 D=8 Up=16 Left=32 Down=64 Right=128; -1 = no keyboard.
extern "C" int RWKeys_CameraMask()
{
    if (@available(iOS 14.0, *))
    {
        GCKeyboardInput* k = GCKeyboard.coalescedKeyboard.keyboardInput;
        if (k == nil) return -1;
        int m = 0;
        if ([k buttonForKeyCode:GCKeyCodeKeyW].pressed) m |= 1;
        if ([k buttonForKeyCode:GCKeyCodeKeyA].pressed) m |= 2;
        if ([k buttonForKeyCode:GCKeyCodeKeyS].pressed) m |= 4;
        if ([k buttonForKeyCode:GCKeyCodeKeyD].pressed) m |= 8;
        if ([k buttonForKeyCode:GCKeyCodeUpArrow].pressed) m |= 16;
        if ([k buttonForKeyCode:GCKeyCodeLeftArrow].pressed) m |= 32;
        if ([k buttonForKeyCode:GCKeyCodeDownArrow].pressed) m |= 64;
        if ([k buttonForKeyCode:GCKeyCodeRightArrow].pressed) m |= 128;
        return m;
    }
    return -1;
}
