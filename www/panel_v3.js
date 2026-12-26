(() => {
  "use strict";

  const exchanges = {
    BINANCE: { url: "wss://stream.binance.com:443/ws/btcusdt@trade", price: null, ws: null, retry: 2000 },
    COINBASE: { url: "wss://advanced-trade-ws.coinbase.com", price: null, ws: null, retry: 2000 },
    KRAKEN: { url: "wss://ws.kraken.com/v2", price: null, ws: null, retry: 2000 }
  };

  const $ = id => document.getElementById(id);
  const money = n => Number.isFinite(Number(n))
    ? "$" + Number(n).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    : "--";

  function estado(exchange, texto, color) {
    const el = $("v3" + exchange.charAt(0) + exchange.slice(1).toLowerCase());
    if (el) {
      el.textContent = texto;
      el.style.color = color || "#f5b942";
    }
  }

  function actualizarPrecio() {
    const precios = Object.values(exchanges)
      .map(x => x.price)
      .filter(Number.isFinite)
      .sort((a, b) => a - b);

    if (!precios.length) return;

    const medio = precios.length % 2
      ? precios[(precios.length - 1) / 2]
      : (precios[precios.length / 2 - 1] + precios[precios.length / 2]) / 2;

    if ($("v3LivePrice")) $("v3LivePrice").textContent = money(medio);
  }

  function guardarPrecio(nombre, precio) {
    const n = Number(precio);
    if (!Number.isFinite(n) || n <= 0) return;
    exchanges[nombre].price = n;
    estado(nombre, "CONECTADO", "#20d997");
    actualizarPrecio();
  }

  function conectar(nombre) {
    const ex = exchanges[nombre];
    try {
      const ws = new WebSocket(ex.url);
      ex.ws = ws;

      ws.onopen = () => {
        ex.retry = 2000;
        estado(nombre, "CONECTADO", "#20d997");

        if (nombre === "COINBASE") {
          ws.send(JSON.stringify({
            type: "subscribe",
            product_ids: ["BTC-USD"],
            channel: "market_trades"
          }));
        }

        if (nombre === "KRAKEN") {
          ws.send(JSON.stringify({
            method: "subscribe",
            params: { channel: "trade", symbol: ["BTC/USD"] }
          }));
        }
      };

      ws.onmessage = event => {
        try {
          const d = JSON.parse(event.data);

          if (nombre === "BINANCE" && d.p) {
            guardarPrecio(nombre, d.p);
          }

          if (nombre === "COINBASE" && d.channel === "market_trades") {
            for (const grupo of (d.events || [])) {
              for (const trade of (grupo.trades || [])) {
                guardarPrecio(nombre, trade.price);
              }
            }
          }

          if (nombre === "KRAKEN" && d.channel === "trade") {
            for (const trade of (d.data || [])) {
              guardarPrecio(nombre, trade.price);
            }
          }
        } catch (_) {}
      };

      ws.onerror = () => {
        estado(nombre, "ERROR DE CONEXIÓN", "#ff5573");
      };

      ws.onclose = () => {
        estado(nombre, "RECONECTANDO...", "#f5b942");
        const espera = ex.retry;
        ex.retry = Math.min(ex.retry * 1.7, 30000);
        setTimeout(() => conectar(nombre), espera);
      };
    } catch (_) {
      estado(nombre, "NO DISPONIBLE", "#ff5573");
      setTimeout(() => conectar(nombre), ex.retry);
      ex.retry = Math.min(ex.retry * 1.7, 30000);
    }
  }

  function mostrarResumen(data) {
    const ultima = data.ultima_senal || {};
    const stats = data.estadisticas_horizontes || {};
    const cinco = stats["5 minutos"] || {};

    if ($("v3Signal")) {
      $("v3Signal").textContent = ultima.senal || "SIN DATOS";
      const s = String(ultima.senal || "").toUpperCase();
      $("v3Signal").style.color = s.includes("COMPRA") || s.includes("ALCISTA")
        ? "#20d997" : s.includes("VENTA") || s.includes("BAJISTA")
        ? "#ff5573" : "#f5b942";
    }

    if ($("v3Price")) $("v3Price").textContent = money(ultima.precio_referencia);
    if ($("v3Score")) $("v3Score").textContent =
      Number.isFinite(Number(ultima.puntuacion)) ? Number(ultima.puntuacion).toFixed(2) : "--";
    if ($("v3Confidence")) $("v3Confidence").textContent =
      Number.isFinite(Number(ultima.confianza_experimental))
        ? Number(ultima.confianza_experimental).toFixed(1) + "/100" : "--";

    if ($("v3TotalSignals")) $("v3TotalSignals").textContent = data.total_senales ?? "--";
    if ($("v3TotalEvaluations")) $("v3TotalEvaluations").textContent = data.total_evaluaciones ?? "--";
    if ($("v3Wins5")) $("v3Wins5").textContent = cinco.aciertos ?? "--";
    if ($("v3Accuracy5")) $("v3Accuracy5").textContent =
      cinco.precision_porcentual == null ? "Sin datos" : cinco.precision_porcentual + "%";

    const contenedor = $("v3Horizons");
    if (contenedor) {
      contenedor.innerHTML = "";
      for (const nombre of ["5 minutos", "15 minutos", "30 minutos", "60 minutos"]) {
        const dato = stats[nombre] || {};
        const tarjeta = document.createElement("div");
        tarjeta.className = "period-card";
        const precision = dato.precision_porcentual == null
          ? "Sin datos suficientes" : dato.precision_porcentual + "% de aciertos";
        tarjeta.innerHTML =
          `<small>${nombre}</small>` +
          `<strong>${dato.evaluaciones_validas ?? 0} evaluaciones válidas</strong>` +
          `<span>${dato.aciertos ?? 0} aciertos · ${dato.fallos ?? 0} fallos</span>` +
          `<span class="muted">${precision}</span>`;
        contenedor.appendChild(tarjeta);
      }
    }

    if ($("v3Updated")) $("v3Updated").textContent =
      "Resumen generado: " + (data.generado_utc || "fecha no disponible");
    if ($("v3Status")) $("v3Status").textContent =
      data.nota || "Estadísticas experimentales; no son garantías de resultados.";
  }

  async function cargarResumen() {
    try {
      const respuesta = await fetch("./v3_resumen.json?t=" + Date.now(), { cache: "no-store" });
      if (!respuesta.ok) throw new Error("HTTP " + respuesta.status);
      mostrarResumen(await respuesta.json());
    } catch (error) {
      if ($("v3Status")) $("v3Status").textContent =
        "No se pudo cargar v3_resumen.json. Comprueba que esté publicado junto a index.html.";
    }
  }

  conectar("BINANCE");
  conectar("COINBASE");
  conectar("KRAKEN");
  cargarResumen();
  setInterval(cargarResumen, 60000);
})();
