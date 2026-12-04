/* SPDX-License-Identifier: GPL-3.0-only */
#include "bridge_limits.h"
#include <assert.h>
#include <limits.h>
int main(void) {
    assert(valid_frame(3840, 2160));
    assert(!valid_frame(7680, 4320));
    assert(!valid_frame(0, 10));
    assert(!valid_frame(-1, 10));
    assert(!valid_frame(INT_MAX, INT_MAX));
    assert(valid_frame(8192, 1024));
    assert(valid_span(8, 2, 8, 16));
    assert(!valid_span(8, 2, 8, 15));
    assert(!valid_span(-1, 2, 8, UINT32_MAX));
    assert(!valid_span(INT_MAX, 4, 1, UINT32_MAX));
    assert(valid_span(INT_MAX, 2, 1, UINT32_MAX));
    for (unsigned a = 0; a <= 255; ++a) {
        assert(over_channel(255, 0, a) == a);
        assert(over_channel(0, 0, a) == 0);
        assert(over_channel(255, 255, a) == 255);
    }
    assert(over_channel(200, 30, 127) == 115);
    return 0;
}
