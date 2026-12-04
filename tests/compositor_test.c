/* SPDX-License-Identifier: GPL-3.0-only */
#include "../src/main/c/bridge.c"
#include <assert.h>
int main(void) {
    uint8_t pixels[16] = {0};
    const uint8_t mask[] = {255, 255, 255, 255};
    AndroidBitmapInfo frame = {.width = 2, .height = 2, .stride = 8, .format = 1};
    ASS_Image image = {.w = 2,
                       .h = 2,
                       .stride = 2,
                       .bitmap = (uint8_t *)mask,
                       .color = 0xff00007f,
                       .dst_x = 0,
                       .dst_y = 0};
    paint(pixels, &frame, &image);
    assert(pixels[0] == 128 && pixels[1] == 0 && pixels[2] == 0 && pixels[3] == 128);
    image.color = 0x0000ff7f;
    paint(pixels, &frame, &image);
    assert(pixels[0] == 64 && pixels[1] == 0 && pixels[2] == 128 && pixels[3] == 192);
    memset(pixels, 0, sizeof(pixels));
    image.color = 0x00ff0000;
    image.dst_x = -1;
    image.dst_y = -1;
    paint(pixels, &frame, &image);
    assert(pixels[1] == 255 && pixels[3] == 255);
    for (int i = 4; i < 16; i++)
        assert(pixels[i] == 0);
    image.dst_x = INT32_MAX;
    image.dst_y = INT32_MAX;
    paint(pixels, &frame, &image); /* Offscreen arithmetic must not overflow or write. */
    assert(pixels[1] == 255);
    return 0;
}
