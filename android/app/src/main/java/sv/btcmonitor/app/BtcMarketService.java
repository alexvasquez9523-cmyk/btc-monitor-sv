package sv.btcmonitor.app;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;

import androidx.core.app.NotificationCompat;

import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.Response;
import okhttp3.WebSocket;
import okhttp3.WebSocketListener;

import org.json.JSONObject;

import java.util.concurrent.TimeUnit;

public class BtcMarketService extends Service {

    public static final String ACTION_MARKET_DATA =
            "sv.btcmonitor.app.MARKET_DATA";

    public static final String ACTION_MARKET_STATUS =
            "sv.btcmonitor.app.MARKET_STATUS";

    private static final String CHANNEL_ID = "btc_market_channel";
    private static final int NOTIFICATION_ID = 7301;

    private static final String BINANCE_URL =
            "wss://stream.binance.com:9443/stream?streams=" +
            "btcusdt@kline_1m/" +
            "btcusdt@kline_5m/" +
            "btcusdt@kline_15m/" +
            "btcusdt@kline_1h/" +
            "btcusdt@kline_4h/" +
            "btcusdt@kline_1d/" +
            "btcusdt@kline_1w/" +
            "btcusdt@kline_1M/" +
            "btcusdt@ticker";

    private OkHttpClient client;
    private WebSocket socket;

    private final Handler handler =
            new Handler(Looper.getMainLooper());

    private boolean detenido = false;
    private boolean reconexionProgramada = false;
    private int intentos = 0;

    private final Runnable reconectar = () -> {
        reconexionProgramada = false;
        conectar();
    };

    private void publicarEstado(String estado) {
        getSharedPreferences("btc_market", MODE_PRIVATE)
                .edit()
                .putString("connection_status", estado)
                .putLong("connection_status_utc", System.currentTimeMillis())
                .apply();

        Intent evento = new Intent(ACTION_MARKET_STATUS);
        evento.setPackage(getPackageName());
        evento.putExtra("status", estado);
        sendBroadcast(evento);
    }

    @Override
    public void onCreate() {
        super.onCreate();

        crearCanalNotificacion();

        client = new OkHttpClient.Builder()
                .pingInterval(20, TimeUnit.SECONDS)
                .connectTimeout(20, TimeUnit.SECONDS)
                .readTimeout(0, TimeUnit.MILLISECONDS)
                .retryOnConnectionFailure(true)
                .build();
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {

        if (detenido) detenido = false;

        publicarEstado("CONNECTING");
        iniciarNotificacion("Conectando con Binance...");

        if (socket == null) {
            conectar();
        }

        return START_STICKY;
    }

    private void conectar() {
        if (detenido || client == null) return;

        Request request = new Request.Builder()
                .url(BINANCE_URL)
                .build();

        socket = client.newWebSocket(request, new WebSocketListener() {

            @Override
            public void onOpen(WebSocket webSocket, Response response) {
                intentos = 0;
                publicarEstado("CONNECTED");
                iniciarNotificacion("Conectado a Binance");
            }

            @Override
            public void onMessage(WebSocket webSocket, String text) {
                procesarMensaje(text);
            }

            @Override
            public void onFailure(
                    WebSocket webSocket,
                    Throwable error,
                    Response response) {

                if (socket == webSocket) socket = null;
                if (!detenido) {
                    publicarEstado("RECONNECTING");
                    iniciarNotificacion("Reconectando con Binance...");
                    programarReconexion();
                }
            }

            @Override
            public void onClosed(
                    WebSocket webSocket,
                    int code,
                    String reason) {

                if (socket == webSocket) socket = null;
                if (!detenido) {
                    publicarEstado("RECONNECTING");
                    iniciarNotificacion("Reconectando con Binance...");
                    programarReconexion();
                }
            }
        });
    }

    private void procesarMensaje(String mensaje) {
        try {
            JSONObject raiz = new JSONObject(mensaje);
            JSONObject datos = raiz.optJSONObject("data");

            if (datos == null) return;

            SharedPreferences prefs =
                    getSharedPreferences("btc_market", MODE_PRIVATE);

            prefs.edit()
                    .putLong("last_message_utc", System.currentTimeMillis())
                    .apply();

            if ("24hrTicker".equals(datos.optString("e"))) {
                prefs.edit()
                        .putString("ultimo_ticker", mensaje)
                        .apply();

            } else if ("kline".equals(datos.optString("e"))) {

                JSONObject k = datos.optJSONObject("k");

                if (k != null && k.optBoolean("x")) {
                    String intervalo = k.optString("i");

                    prefs.edit()
                            .putString("vela_" + intervalo, mensaje)
                            .apply();
                }
            }

            Intent evento = new Intent(ACTION_MARKET_DATA);
            evento.setPackage(getPackageName());
            evento.putExtra("payload", mensaje);
            sendBroadcast(evento);

        } catch (Exception error) {
            android.util.Log.e(
                    "BTC_MARKET",
                    "Error procesando mensaje Binance",
                    error
            );
        }
    }

    private void programarReconexion() {
        if (detenido || reconexionProgramada) return;

        long espera = Math.min(
                30000,
                2000L * (1L << Math.min(intentos, 4))
        );

        intentos++;
        reconexionProgramada = true;

        handler.removeCallbacks(reconectar);
        handler.postDelayed(reconectar, espera);
    }

    private void crearCanalNotificacion() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationChannel canal = new NotificationChannel(
                    CHANNEL_ID,
                    "Radar BTC en segundo plano",
                    NotificationManager.IMPORTANCE_LOW
            );

            canal.setDescription(
                    "Conexión de mercado Binance para BTC MONITOR SV"
            );

            NotificationManager manager =
                    getSystemService(NotificationManager.class);

            manager.createNotificationChannel(canal);
        }
    }

    private void iniciarNotificacion(String estado) {
        Intent abrir = new Intent(this, MainActivity.class);

        PendingIntent pending = PendingIntent.getActivity(
                this,
                0,
                abrir,
                PendingIntent.FLAG_UPDATE_CURRENT |
                        PendingIntent.FLAG_IMMUTABLE
        );

        Notification notification =
                new NotificationCompat.Builder(this, CHANNEL_ID)
                        .setSmallIcon(android.R.drawable.stat_notify_sync)
                        .setContentTitle("BTC MONITOR SV")
                        .setContentText(estado)
                        .setContentIntent(pending)
                        .setOngoing(true)
                        .setOnlyAlertOnce(true)
                        .setPriority(NotificationCompat.PRIORITY_LOW)
                        .build();

        if (Build.VERSION.SDK_INT >= 34) {
            startForeground(
                    NOTIFICATION_ID,
                    notification,
                    ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE
            );
        } else {
            startForeground(NOTIFICATION_ID, notification);
        }
    }

    @Override
    public void onDestroy() {
        detenido = true;
        publicarEstado("STOPPED");

        handler.removeCallbacksAndMessages(null);

        if (socket != null) {
            socket.close(1000, "Servicio detenido");
            socket = null;
        }

        if (client != null) {
            client.dispatcher().executorService().shutdown();
            client.connectionPool().evictAll();
        }

        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
