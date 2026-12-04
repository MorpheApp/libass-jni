/* SPDX-License-Identifier: GPL-3.0-only */
#ifndef CAPTION_ASS_LIMITS_H
#define CAPTION_ASS_LIMITS_H
#include <stdbool.h>
#include <stdint.h>
#define ASS_SCRIPT_LIMIT (1024 * 1024)
#define ASS_EVENT_LIMIT 10000
#define ASS_FONT_LIMIT (2 * 1024 * 1024)
#define ASS_FONT_TOTAL_LIMIT (8 * 1024 * 1024)
#define ASS_FONT_COUNT_LIMIT 16
#define ASS_IMAGE_LIMIT 1024
#define ASS_MASK_LIMIT (24LL * 1024 * 1024)
#define ASS_DIMENSION_LIMIT 8192
#define ASS_FRAME_LIMIT (8LL * 1024 * 1024)
static inline bool valid_frame(int width, int height) {
    return width > 0 && height > 0 && width <= ASS_DIMENSION_LIMIT &&
           height <= ASS_DIMENSION_LIMIT && (int64_t)width * height <= ASS_FRAME_LIMIT;
}
/* Validate the addressable row span before pointer arithmetic, including on 32-bit ABIs. */
static inline bool valid_span(int64_t stride, int64_t height, int64_t width, uint64_t limit) {
    if (stride < 0 || height < 0 || width < 0 || stride < width)
        return false;
    if (height == 0 || width == 0)
        return true;
    return (uint64_t)width <= limit &&
           (uint64_t)(height - 1) <= (limit - (uint64_t)width) / (stride ? (uint64_t)stride : 1);
}
static inline unsigned over_channel(unsigned src, unsigned dst, unsigned alpha) {
    return (src * alpha + dst * (255 - alpha) + 127) / 255;
}
#endif
