package com.xiaomi.subscreencenter;

import android.app.Activity;
import android.app.ActivityOptions;
import android.content.ComponentName;
import android.content.Intent;
import android.graphics.Color;
import android.os.Bundle;
import android.os.SystemClock;
import android.util.Log;
import android.widget.FrameLayout;
import android.view.ViewGroup;

/**
 * Stand-in for the donor rear-screen package: HyperOS 4 launches
 * com.xiaomi.subscreencenter/.SubScreenLauncher on the secondary display.
 * We take that slot and immediately hand the display over to the real
 * Mi 11 Ultra rear-screen app (com.xiaomi.misubscreenui).
 *
 * Hand-over is re-attempted in onResume/onNewIntent as well: after the
 * display sleeps or the task is dismissed, WindowManager resumes this
 * home activity again without re-creating it, and without the retry the
 * rear screen would stay on this black stand-in.
 */
public class SubScreenLauncher extends Activity {
    private static final String TAG = "ProxySubScreen";
    private static final String TARGET_PKG = "com.xiaomi.misubscreenui";
    private static final String TARGET_CLS = "com.xiaomi.misubscreenui.SubScreenMainActivity";
    private static final long HANDOVER_THROTTLE_MS = 1500;

    private long mLastHandover;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Color.BLACK);
        setContentView(root, new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        Log.i(TAG, "SubScreenLauncher started on display " + currentDisplayId() + " task=" + getTaskId());
        handOver("create");
    }

    @Override
    protected void onResume() {
        super.onResume();
        handOver("resume");
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        handOver("newIntent");
    }

    private int currentDisplayId() {
        int displayId = 1;
        try {
            if (getDisplay() != null) displayId = getDisplay().getDisplayId();
        } catch (Throwable t) {
            Log.w(TAG, "getDisplay failed", t);
        }
        return displayId;
    }

    private void handOver(String why) {
        long now = SystemClock.uptimeMillis();
        if (now - mLastHandover < HANDOVER_THROTTLE_MS) {
            return;
        }
        mLastHandover = now;
        int displayId = currentDisplayId();
        try {
            Intent i = new Intent();
            i.setComponent(new ComponentName(TARGET_PKG, TARGET_CLS));
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            ActivityOptions o = ActivityOptions.makeBasic();
            o.setLaunchDisplayId(displayId);
            startActivity(i, o.toBundle());
            Log.i(TAG, "handed display " + displayId + " to " + TARGET_PKG + " (" + why + ")");
        } catch (Throwable t) {
            Log.e(TAG, "hand-over failed (" + why + "): " + t, t);
        }
    }
}
