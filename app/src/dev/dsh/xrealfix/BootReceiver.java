package dev.dsh.xrealfix;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

public class BootReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context context, Intent intent) {
        try {
            Intent svc = new Intent(context, HealService.class);
            context.startForegroundService(svc);
        } catch (Throwable ignored) {
        }
    }
}
