/* SPDX-License-Identifier: GPL-3.0-only
 * Copyright (c) 2026 itolkien
 */
#include "bridge_limits.h"
#include <android/bitmap.h>
#include <ass/ass.h>
#include <jni.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    ASS_Library *library;
    ASS_Renderer *renderer;
    ASS_Track *track;
    int width, height, storage_width, storage_height;
    bool rendered;
} Session;

static void dispose(Session *s) {
    if (!s)
        return;
    if (s->track)
        ass_free_track(s->track);
    if (s->renderer)
        ass_renderer_done(s->renderer);
    if (s->library)
        ass_library_done(s->library);
    free(s);
}

/* Do not copy script text, font names or paths into Android logs. */
static void quiet(int level, const char *format, va_list args, void *data) {
    (void)level;
    (void)format;
    (void)args;
    (void)data;
}

static char *bytes(JNIEnv *env, jbyteArray array, int limit, int *length) {
    if (!array)
        return NULL;
    jsize n = (*env)->GetArrayLength(env, array);
    if (n <= 0 || n > limit)
        return NULL;
    char *result = malloc((size_t)n + 1);
    if (!result)
        return NULL;
    (*env)->GetByteArrayRegion(env, array, 0, n, (jbyte *)result);
    if ((*env)->ExceptionCheck(env)) {
        free(result);
        return NULL;
    }
    result[n] = 0;
    *length = n;
    return result;
}

JNIEXPORT jlong JNICALL Java_io_github_itolkien_captionass_AssSession_create(
    JNIEnv *env, jclass cls, jbyteArray script, jobjectArray names, jobjectArray fonts) {
    (void)cls;
    int length = 0;
    char *text = bytes(env, script, ASS_SCRIPT_LIMIT, &length);
    if (!text)
        return 0;
    Session *s = calloc(1, sizeof(*s));
    if (!s) {
        free(text);
        return 0;
    }
    s->library = ass_library_init();
    if (!s->library)
        goto failed;
    ass_set_message_cb(s->library, quiet, NULL);
    ass_set_extract_fonts(s->library, 1);
    if (!names || !fonts)
        goto failed;
    int count = (*env)->GetArrayLength(env, fonts);
    if (count > ASS_FONT_COUNT_LIMIT || count != (*env)->GetArrayLength(env, names))
        goto failed;
    int total = 0;
    for (int i = 0; i < count; ++i) {
        jstring name = (*env)->GetObjectArrayElement(env, names, i);
        if ((*env)->ExceptionCheck(env) || !name)
            goto failed;
        jbyteArray font = (*env)->GetObjectArrayElement(env, fonts, i);
        if ((*env)->ExceptionCheck(env) || !name || !font) {
            if (name)
                (*env)->DeleteLocalRef(env, name);
            if (font)
                (*env)->DeleteLocalRef(env, font);
            goto failed;
        }
        int n = 0;
        char *data = bytes(env, font, ASS_FONT_LIMIT, &n);
        if (!data || total > ASS_FONT_TOTAL_LIMIT - n ||
            (*env)->GetStringUTFLength(env, name) > 255) {
            free(data);
            (*env)->DeleteLocalRef(env, name);
            (*env)->DeleteLocalRef(env, font);
            goto failed;
        }
        const char *label = (*env)->GetStringUTFChars(env, name, NULL);
        if (!label) {
            free(data);
            (*env)->DeleteLocalRef(env, name);
            (*env)->DeleteLocalRef(env, font);
            goto failed;
        }
        ass_add_font(s->library, label, data, n);
        (*env)->ReleaseStringUTFChars(env, name, label);
        (*env)->DeleteLocalRef(env, name);
        (*env)->DeleteLocalRef(env, font);
        free(data);
        total += n;
    }
    s->track = ass_read_memory(s->library, text, length, NULL);
    free(text);
    text = NULL;
    if (!s->track || s->track->n_events <= 0 || s->track->n_events > ASS_EVENT_LIMIT)
        goto failed;
    s->renderer = ass_renderer_init(s->library);
    if (!s->renderer)
        goto failed;
    ass_set_cache_limits(s->renderer, 4096, 16);
    /* Use the dependency's Android Fontconfig fallback and embedded/supplied fonts. */
    ass_set_fonts(s->renderer, NULL, "sans-serif", ASS_FONTPROVIDER_AUTODETECT, NULL, 1);
    return (jlong)(intptr_t)s;
failed:
    free(text);
    dispose(s);
    return 0;
}

JNIEXPORT void JNICALL Java_io_github_itolkien_captionass_AssSession_destroy(JNIEnv *env,
                                                                             jclass cls,
                                                                             jlong handle) {
    (void)env;
    (void)cls;
    dispose((Session *)(intptr_t)handle);
}

static void paint(uint8_t *pixels, const AndroidBitmapInfo *frame, const ASS_Image *image) {
    int64_t right = (int64_t)image->dst_x + image->w;
    int64_t bottom = (int64_t)image->dst_y + image->h;
    int left = image->dst_x > 0 ? image->dst_x : 0;
    int top = image->dst_y > 0 ? image->dst_y : 0;
    if (right > frame->width)
        right = frame->width;
    if (bottom > frame->height)
        bottom = frame->height;
    if (left >= right || top >= bottom)
        return;
    unsigned red = image->color >> 24, green = (image->color >> 16) & 255;
    unsigned blue = (image->color >> 8) & 255, opacity = 255 - (image->color & 255);
    for (int y = top; y < bottom; ++y) {
        const uint8_t *mask = image->bitmap + ((int64_t)y - image->dst_y) * image->stride +
                              ((int64_t)left - image->dst_x);
        uint8_t *dst = pixels + (size_t)y * frame->stride + (size_t)left * 4;
        for (int x = left; x < right; ++x, ++mask, dst += 4) {
            unsigned a = (*mask * opacity + 127) / 255;
            dst[0] = over_channel(red, dst[0], a);
            dst[1] = over_channel(green, dst[1], a);
            dst[2] = over_channel(blue, dst[2], a);
            dst[3] = a + (dst[3] * (255 - a) + 127) / 255;
        }
    }
}

JNIEXPORT jint JNICALL Java_io_github_itolkien_captionass_AssSession_renderNative(
    JNIEnv *env, jclass cls, jlong handle, jlong time, jobject bitmap, jint storage_width,
    jint storage_height) {
    (void)cls;
    Session *s = (Session *)(intptr_t)handle;
    AndroidBitmapInfo info;
    if (!s || time < 0 || !bitmap || storage_width <= 0 || storage_height <= 0 ||
        storage_width > 32768 || storage_height > 32768 ||
        AndroidBitmap_getInfo(env, bitmap, &info) != ANDROID_BITMAP_RESULT_SUCCESS ||
        info.format != ANDROID_BITMAP_FORMAT_RGBA_8888 || !valid_frame(info.width, info.height) ||
        info.stride < info.width * 4 ||
        !valid_span(info.stride, info.height, info.stride, SIZE_MAX))
        return -1;
    bool resized = s->width != (int)info.width || s->height != (int)info.height ||
                   s->storage_width != storage_width || s->storage_height != storage_height;
    if (resized) {
        ass_set_frame_size(s->renderer, info.width, info.height);
        ass_set_storage_size(s->renderer, storage_width, storage_height);
        s->width = info.width;
        s->height = info.height;
        s->storage_width = storage_width;
        s->storage_height = storage_height;
    }
    int changed = 0;
    ASS_Image *images = ass_render_frame(s->renderer, s->track, time, &changed);
    if (!changed && !resized && s->rendered)
        return 0;
    s->rendered = false; /* Rejected output must never become an unchanged-frame cache hit. */
    int count = 0;
    int64_t area = 0;
    for (ASS_Image *im = images; im; im = im->next) {
        if (++count > ASS_IMAGE_LIMIT || im->w < 0 || im->h < 0 ||
            !valid_span(im->stride, im->h, im->w, SIZE_MAX) || (im->w && im->h && !im->bitmap))
            return -1;
        area += (int64_t)im->w * im->h;
        if (area > ASS_MASK_LIMIT)
            return -1;
    }
    void *pixels = NULL;
    if (AndroidBitmap_lockPixels(env, bitmap, &pixels) != ANDROID_BITMAP_RESULT_SUCCESS)
        return -1;
    if (!pixels) {
        AndroidBitmap_unlockPixels(env, bitmap);
        return -1;
    }
    memset(pixels, 0, (size_t)info.stride * info.height);
    for (ASS_Image *im = images; im; im = im->next)
        paint(pixels, &info, im);
    int result = AndroidBitmap_unlockPixels(env, bitmap);
    if (result != ANDROID_BITMAP_RESULT_SUCCESS)
        return -1;
    s->rendered = true;
    return images ? 1 : 2;
}

JNIEXPORT void JNICALL Java_io_github_itolkien_captionass_AssSession_invalidateNative(
    JNIEnv *env, jclass cls, jlong handle) {
    (void)env;
    (void)cls;
    Session *s = (Session *)(intptr_t)handle;
    if (s)
        s->rendered = false;
}
