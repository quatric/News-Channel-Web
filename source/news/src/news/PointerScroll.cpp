#include <news/PointerScroll.h>
#include <news/System.h>
#include <nw4r/math/math_triangular.h>

using namespace nw4r;

f32 PCVIGetScroll(); // src/pc/sdk/vi.cpp: a finger dragging the page, in screen heights per frame


static inline BOOL IsInDeadZone(f32 d) {
    return d < 20.0f && d > -20.0f;
}

static inline f32 CosRad(f32 rad) {
    return math::CosFIdx(40.743664f * rad);
}

PointerScroll::PointerScroll() {
    Init();
}

void PointerScroll::Reset() {
    Init();
}

void PointerScroll::UpdateChannel(s32 chan) {
    f32* delta = &mDelta[chan];
    s32* timer = &mTimer[chan];
    s32* dir = &mDir[chan];
    // A finger dragging the page (or coasting): the list follows it, 10 times a frame's lines make the game's step.
    f32 drag = chan == 0 ? PCVIGetScroll() : 0.0f;
    if (drag != 0.0f) {
        *delta = drag * (456.0f + 2.0f * GetScreenInset()) * 10.0f;
        *timer = 0;
        return;
    }
    f32 d = 228.0f - gCursorY[chan][0];
    *delta = d;
    if (IsInDeadZone(d)) {
        *delta = 0.0f;
        return;
    }
    if (*timer > 0) {
        (*timer)--;
    }
    if (*timer == 0) {
        *dir = *delta > 0.0f ? 1 : 2;
        f32 max = 185.2f;
        f32 t = __fabsf(*delta) - 20.0f;
        if (t > max) {
            t = max;
        }
        *timer = (s32)(23.0f * CosRad(1.5707964f * t / max)) + 1;
    }
}

void PointerScroll::Update() {
    s32* timer = mTimer;
    s32* dir = mDir;
    for (s32 i = 0; i < 4; i++, dir++, timer++) {
        *dir = 0;
        if (gHold[i] & 0x400) {
            mActive = true;
            UpdateChannel(i);
        } else {
            *timer = 0;
        }
    }
}
