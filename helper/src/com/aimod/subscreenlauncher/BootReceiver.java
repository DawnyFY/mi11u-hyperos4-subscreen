package com.aimod.subscreenlauncher;

import android.app.ActivityOptions;
import android.app.AlarmManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.util.Log;

/**
 * Puts the Mi 11 Ultra rear-screen app (com.xiaomi.misubscreenui) onto the
 * secondary display after boot: HyperOS 4 has no MIUI sub-screen service, so
 * nothing launches it there by itself.
 */
public class BootReceiver extends BroadcastReceiver {

    private static final String TAG = "SubScreenLauncher";
    private static final String TARGET_PKG = "com.xiaomi.misubscreenui";
    private static final String TARGET_CLS = "com.xiaomi.misubscreenui.SubScreenMainActivity";
    private static final int TARGET_DISPLAY = 1;
    private static final String ACTION_RETRY = "com.aimod.subscreenlauncher.RETRY";
    private static final int[] RETRY_SECONDS = {8, 20, 45, 90, 180};

    @Override
    public void onReceive(Context context, Intent intent) {
        String action = intent == null ? "null" : intent.getAction();
        Log.i(TAG, "onReceive action=" + action + " uid=" + android.os.Process.myUid());
        Context app = context.getApplicationContext();

        if ("com.aimod.subscreenlauncher.TEST".equals(action)) {
            launch(app, "test");
            return;
        }
        if (ACTION_RETRY.equals(action)) {
            launch(app, "retry");
            return;
        }
        applySettings(app);
        launch(app, "boot");
        for (int sec : RETRY_SECONDS) {
            scheduleRetry(app, sec);
        }
    }

    /** MIUI resets these on every boot, so re-apply them once boot completes. */
    private void applySettings(Context c) {
        try {
            android.provider.Settings.System.putInt(c.getContentResolver(), "subscreen_display_time", 3600000);
            android.provider.Settings.System.putInt(c.getContentResolver(), "subscreen_gesture_wakeup", 1);
            Log.i(TAG, "applied subscreen_display_time=3600000");
        } catch (Throwable t) {
            Log.e(TAG, "applySettings failed: " + t, t);
        }
    }

    private void scheduleRetry(Context c, int seconds) {
        try {
            Intent i = new Intent(c, BootReceiver.class).setAction(ACTION_RETRY);
            PendingIntent pi = PendingIntent.getBroadcast(c, seconds, i,
                    PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
            AlarmManager am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
            am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP,
                    System.currentTimeMillis() + seconds * 1000L, pi);
        } catch (Throwable t) {
            Log.w(TAG, "scheduleRetry failed: " + t);
        }
    }

    private void launch(Context c, String why) {
        try {
            Intent i = new Intent();
            i.setComponent(new ComponentName(TARGET_PKG, TARGET_CLS));
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            ActivityOptions opts = ActivityOptions.makeBasic();
            opts.setLaunchDisplayId(TARGET_DISPLAY);
            c.startActivity(i, opts.toBundle());
            Log.i(TAG, "launch(" + why + ") -> display " + TARGET_DISPLAY + " OK");
        } catch (Throwable t) {
            Log.e(TAG, "launch(" + why + ") FAILED: " + t, t);
        }
    }
}
