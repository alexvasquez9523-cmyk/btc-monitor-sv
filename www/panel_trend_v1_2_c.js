(() => {
  "use strict";

  const URL_ESTADO = "./data/trend_v1_2_c_estado.json";

  const porId = (id) => document.getElementById(id);
  const usd = (n) => Number(n).toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2
  });

  function mostrar(id, valor) {
    const elemento = porId(id);
    if (elemento) elemento.textContent = valor;
  }

  async function actualizarTrendV12C() {
    try {
      const respuesta = await fetch(
        URL_ESTADO + "?t=" + Date.now(),
        { cache: "no-store" }
      );

      if (!respuesta.ok) {
        throw new Error("HTTP " + respuesta.status);
      }

      const d = await respuesta.json();
      const s = d.simulacion || {};
      const i = d.indicadores || {};
      const p = s.posicion_abierta;

      mostrar("trendSignal", d.senal || "SIN DATOS");
      mostrar("trendPrice", usd(d.precio_btc_usd));
      mostrar("trendCapital", usd(s.capital_virtual_cerrado));
      mostrar("trendPnl", usd(s.pnl_cerrado_usd));
      mostrar("trendTrades", String(s.operaciones_cerradas ?? 0));
      mostrar("trendWinRate", (s.acierto_pct ?? 0) + "%");
      mostrar("trendRsi", i.rsi14 ?? "--");
      mostrar("trendVolume", i.ratio_volumen ?? "--");
      mostrar("trendEma", [
        i.ema20 ?? "--",
        i.ema50 ?? "--",
        i.ema200 ?? "--"
      ].join(" / "));

      const pnl = porId("trendPnl");
      if (pnl) {
        pnl.className = Number(s.pnl_cerrado_usd) >= 0
          ? "green" : "red";
      }

      if (p) {
        mostrar(
          "trendPosition",
          "LONG virtual · Entrada " + usd(p.precio_entrada) +
          " · Stop " + usd(p.stop) +
          " · Objetivo " + usd(p.objetivo)
        );
        mostrar(
          "trendFloating",
          usd(s.pnl_no_realizado_estimado_usd)
        );
      } else {
        mostrar("trendPosition", "Sin posición virtual abierta");
        mostrar("trendFloating", usd(0));
      }

      const fecha = d.ultima_vela_cerrada_utc
        ? new Date(d.ultima_vela_cerrada_utc).toLocaleString()
        : "--";

      mostrar("trendUpdated", "Última vela cerrada: " + fecha);
      mostrar(
        "trendStatus",
        "Datos: " + d.fuente + " · " + d.velas_utilizadas +
        " velas · Modo simulación virtual"
      );
    } catch (error) {
      console.warn("Trend V1.2 C:", error);
      mostrar("trendSignal", "DATOS NO DISPONIBLES");
      mostrar("trendStatus", "No se pudo cargar el estado Trend.");
    }
  }

  window.actualizarTrendV12C = actualizarTrendV12C;
  actualizarTrendV12C();
  setInterval(actualizarTrendV12C, 60000);
})();
