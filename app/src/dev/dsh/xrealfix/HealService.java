package dev.dsh.xrealfix;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.Service;
import android.content.Intent;
import android.os.Build;
import android.os.IBinder;

public class HealService extends Service {
    private Thread worker;
    private volatile boolean running = true;

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        NotificationChannel ch = new NotificationChannel(
                "xrealfix", "XREAL DP Fix", NotificationManager.IMPORTANCE_MIN);
        NotificationManager nm = getSystemService(NotificationManager.class);
        if (nm != null) nm.createNotificationChannel(ch);
        Notification n = new Notification.Builder(this, "xrealfix")
                .setContentTitle("XREAL DP Fix")
                .setContentText("Keeping DisplayPort link healthy")
                .setSmallIcon(android.R.drawable.stat_sys_data_bluetooth)
                .build();
        startForeground(1, n);

        if (worker == null) {
            worker = new Thread(new Runnable() {
                @Override public void run() { loop(); }
            });
            worker.setDaemon(true);
            worker.start();
        }
        return START_STICKY;
    }

    private void loop() {
        while (running) {
            try {
                Process p = Runtime.getRuntime().exec(new String[]{
                        "/product/bin/xsu", "-c", "sh /sdcard/xreal_fix.sh"
                });
                p.waitFor();
                Thread.sleep(60000L);
            } catch (Throwable t) {
                try { Thread.sleep(15000L); } catch (Throwable ignored) {}
            }
        }
    }

    @Override
    public void onDestroy() {
        running = false;
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) { return null; }
}
