/* SPDX-License-Identifier: GPL-3.0-only
 * Copyright (c) 2026 itolkien
 */
package io.github.itolkien.captionass;

import android.graphics.Bitmap;
import java.io.IOException;

/** Owns one script, renderer and library. Does not own a playback clock or network client. */
public final class AssSession implements AutoCloseable {
    public static final int ERROR = -1, UNCHANGED = 0, CHANGED = 1, EMPTY = 2;
    private long handle;

    private static final class Loader {
        static volatile boolean AVAILABLE = load();
        private static boolean load() {
            try {
                System.loadLibrary("ass");
                System.loadLibrary("caption_ass_bridge");
                return true;
            } catch (LinkageError | SecurityException unavailable) {
                return false;
            }
        }
    }

    /** Missing or incompatible native libraries affect only clients of this class. */
    public static boolean isAvailable() {
        return Loader.AVAILABLE;
    }

    public static AssSession open(byte[] script, String[] names, byte[][] fonts)
            throws IOException {
        if (script == null || script.length == 0 || script.length > 1024 * 1024)
            throw new IllegalArgumentException("Script size");
        if (names == null || fonts == null || names.length != fonts.length || fonts.length > 16)
            throw new IllegalArgumentException("Font count");
        int total = 0;
        for (int i = 0; i < fonts.length; i++) {
            if (names[i] == null || names[i].isEmpty() || names[i].length() > 80 || fonts[i] == null
                    || fonts[i].length == 0 || fonts[i].length > 2 * 1024 * 1024)
                throw new IllegalArgumentException("Font size or name");
            total += fonts[i].length;
            if (total > 8 * 1024 * 1024)
                throw new IllegalArgumentException("Font budget");
        }
        if (!isAvailable())
            throw new IOException("ASS native support unavailable");
        try {
            long ptr = create(script, names, fonts);
            if (ptr == 0)
                throw new IOException("ASS script rejected");
            try {
                return new AssSession(ptr);
            } catch (OutOfMemoryError failure) {
                destroy(ptr);
                throw failure;
            }
        } catch (LinkageError | SecurityException unavailable) {
            Loader.AVAILABLE = false;
            throw new IOException("ASS native support unavailable", unavailable);
        }
    }

    private AssSession(long ptr) {
        handle = ptr;
    }

    /**
     * Render into a retained mutable premultiplied ARGB_8888 bitmap. UNCHANGED leaves it untouched.
     * The caller owns bitmap access, session/video ownership and scheduling; use at most one
     * worker. Replacing the target bitmap requires invalidateFrame() before the next render.
     */
    public synchronized int render(
            long timeMs, Bitmap target, int storageWidth, int storageHeight) {
        if (handle == 0)
            throw new IllegalStateException("ASS session closed");
        if (target == null || target.isRecycled() || !target.isMutable()
                || target.getConfig() != Bitmap.Config.ARGB_8888 || !target.isPremultiplied())
            throw new IllegalArgumentException("Bitmap format");
        try {
            return renderNative(handle, timeMs, target, storageWidth, storageHeight);
        } catch (LinkageError | SecurityException unavailable) {
            Loader.AVAILABLE = false;
            return ERROR;
        }
    }

    public synchronized void invalidateFrame() {
        if (handle != 0) {
            try {
                invalidateNative(handle);
            } catch (LinkageError | SecurityException unavailable) {
                Loader.AVAILABLE = false;
            }
        }
    }

    @Override
    public synchronized void close() {
        long ptr = handle;
        handle = 0;
        if (ptr != 0) {
            try {
                destroy(ptr);
            } catch (LinkageError | SecurityException unavailable) {
                Loader.AVAILABLE = false;
            }
        }
    }

    private static native long create(byte[] script, String[] names, byte[][] fonts);
    private static native int renderNative(
            long ptr, long time, Bitmap target, int width, int height);
    private static native void invalidateNative(long ptr);
    private static native void destroy(long ptr);
}
