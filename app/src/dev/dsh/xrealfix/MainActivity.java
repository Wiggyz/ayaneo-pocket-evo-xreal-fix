package dev.dsh.xrealfix;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.widget.TextView;

public class MainActivity extends Activity {
    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        TextView tv = new TextView(this);
        tv.setText("XREAL DP Fix is active.\n\nIt re-applies the DisplayPort EDID fix at boot so the\nXREAL glasses stay at 1920x1080@90 while the hub charges.\n\nYou can close this screen. Reboot is safe now.");
        tv.setPadding(48, 96, 48, 48);
        tv.setTextSize(16f);
        setContentView(tv);
        try {
            startForegroundService(new Intent(this, HealService.class));
        } catch (Throwable ignored) {
        }
    }
}
