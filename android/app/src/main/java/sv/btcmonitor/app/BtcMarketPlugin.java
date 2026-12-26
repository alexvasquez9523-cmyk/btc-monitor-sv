package sv.btcmonitor.app;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;

import androidx.core.content.ContextCompat;

import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

import org.json.JSONObject;

@CapacitorPlugin(name = "BtcMarket")
public class BtcMarketPlugin extends Plugin {

    private BroadcastReceiver receptor;

    @Override
    public void load() {
        super.load();

        receptor = new BroadcastReceiver() {
            @Override
            public void onReceive(Context context, Intent intent) {
                if (intent == null) return;

                String accion = intent.getAction();

                if (BtcMarketService.ACTION_MARKET_DATA.equals(accion)) {
                    String payload = intent.getStringExtra("payload");
                    if (payload == null) return;

                    JSObject evento = new JSObject();
                    evento.put("payload", payload);
                    notifyListeners("marketData", evento);

                } else if (BtcMarketService.ACTION_MARKET_STATUS.equals(accion)) {
                    String estado = intent.getStringExtra("status");
                    if (estado == null) return;

                    JSObject evento = new JSObject();
                    evento.put("status", estado);
                    notifyListeners("marketStatus", evento);
                }
            }
        };

        IntentFilter filtro =
                new IntentFilter(BtcMarketService.ACTION_MARKET_DATA);
        filtro.addAction(BtcMarketService.ACTION_MARKET_STATUS);

        ContextCompat.registerReceiver(
                getContext(),
                receptor,
                filtro,
                ContextCompat.RECEIVER_NOT_EXPORTED
        );
    }

    @PluginMethod
    public void start(PluginCall call) {
        try {
            Intent servicio =
                    new Intent(getContext(), BtcMarketService.class);

            ContextCompat.startForegroundService(
                    getContext(),
                    servicio
            );

            JSObject resultado = new JSObject();
            resultado.put("started", true);
            call.resolve(resultado);

        } catch (Exception error) {
            call.reject("No se pudo iniciar el servicio BTC: " +
                    error.getMessage());
        }
    }

    @PluginMethod
    public void stop(PluginCall call) {
        try {
            Intent servicio =
                    new Intent(getContext(), BtcMarketService.class);

            boolean detenido =
                    getContext().stopService(servicio);

            JSObject resultado = new JSObject();
            resultado.put("stopped", detenido);
            call.resolve(resultado);

        } catch (Exception error) {
            call.reject("No se pudo detener el servicio BTC: " +
                    error.getMessage());
        }
    }

    @PluginMethod
    public void status(PluginCall call) {
        SharedPreferences prefs =
                getContext().getSharedPreferences(
                        "btc_market",
                        Context.MODE_PRIVATE
                );

        JSObject resultado = new JSObject();

        String ticker = prefs.getString("ultimo_ticker", null);

        if (ticker != null) {
            resultado.put("ticker", ticker);
        }

        JSObject velas = new JSObject();

        String[] intervalos = {
                "1m", "5m", "15m", "1h",
                "4h", "1d", "1w", "1M"
        };

        for (String intervalo : intervalos) {
            String vela = prefs.getString(
                    "vela_" + intervalo,
                    null
            );

            if (vela != null) {
                velas.put(intervalo, vela);
            }
        }

        resultado.put("klines", velas);

        String estado = prefs.getString("connection_status", "UNKNOWN");
        resultado.put("connectionStatus", estado);
        resultado.put(
                "connectionStatusUtc",
                prefs.getLong("connection_status_utc", 0)
        );
        resultado.put(
                "lastMessageUtc",
                prefs.getLong("last_message_utc", 0)
        );

        call.resolve(resultado);
    }

    @Override
    protected void handleOnDestroy() {
        if (receptor != null) {
            try {
                getContext().unregisterReceiver(receptor);
            } catch (Exception ignored) {
            }
            receptor = null;
        }

        super.handleOnDestroy();
    }
}
