(() => {
  "use strict";

  const esperar = setInterval(() => {
    const motor = window.BTCRadarPrincipalWS;

    if (!motor) return;

    clearInterval(esperar);

    const estado = document.getElementById("multiStatus");

    function actualizar(d) {
      if (!d || !d.resultados) return;

      const score = Math.max(-100, Math.min(100,
        Number(d.consenso_puntuacion) || 0
      ));

      document.getElementById("gaugeNeedle").style.transform =
        "rotate(" + score * 0.9 + "deg)";

      document.getElementById("multiScore").textContent =
        (score > 0 ? "+" : "") + score.toFixed(2);

      const signal = document.getElementById("multiSignal");
      signal.textContent = d.senal_general || "SIN SEÑAL";
      signal.className = "scenario " +
        (d.senal_general === "COMPRAR" ? "green" :
         d.senal_general === "VENDER" ? "red" : "orange");

      const entradas = Object.entries(d.resultados);
      const vigentes = entradas.filter(([, item]) =>
        !item.dato_desactualizado
      );

      const atrasadas = entradas.length - vigentes.length;

      const compras = vigentes.filter(([, item]) =>
        item.senal === "COMPRAR"
      ).length;

      const ventas = vigentes.filter(([, item]) =>
        item.senal === "VENDER"
      ).length;

      const neutras = vigentes.filter(([, item]) =>
        item.senal === "NEUTRO"
      ).length;

      document.getElementById("multiCount").textContent =
        vigentes.length + "/9";

      document.getElementById("multiSummary").textContent =
        "COMPRAR: " + compras +
        " · VENDER: " + ventas +
        " · NEUTRO: " + neutras +
        " · ATRASADAS: " + atrasadas;

      document.getElementById("multiUpdated").textContent =
        new Date(d.actualizado_utc).toLocaleTimeString("es-SV", {
          timeZone: "America/El_Salvador",
          hour: "2-digit",
          minute: "2-digit",
          second: "2-digit",
          hour12: true
        });

      const nombres = {
        "1min": "1 minuto",
        "5min": "5 minutos",
        "15min": "15 minutos",
        "1h": "1 hora",
        "4h": "4 horas",
        "24h": "24 horas",
        "1sem": "1 semana",
        "1mes": "1 mes",
        "1ano": "1 año"
      };

      const grid = document.getElementById("periodGrid");
      grid.replaceChildren();

      for (const [clave, item] of entradas) {
        const card = document.createElement("div");
        card.className = "period-card";

        const raw = Number(item.puntuacion);
        const valor = Number.isFinite(raw)
          ? Math.max(-100, Math.min(100, raw))
          : 0;

        card.innerHTML = `
          <small class="period-title"></small>
          <div class="mini-gauge">
            <svg viewBox="0 0 180 108" role="img">
              <path d="M20 90 A70 70 0 0 1 55 29"
                fill="none" stroke="#ef4444" stroke-width="10"
                stroke-linecap="round"/>
              <path d="M55 29 A70 70 0 0 1 125 29"
                fill="none" stroke="#f7931a" stroke-width="10"/>
              <path d="M125 29 A70 70 0 0 1 160 90"
                fill="none" stroke="#22c55e" stroke-width="10"
                stroke-linecap="round"/>
              <line class="mini-needle" x1="90" y1="90"
                x2="90" y2="29" stroke="#ffffff"
                stroke-width="2.5" stroke-linecap="round"/>
              <circle cx="90" cy="90" r="4.5" fill="#f7931a"/>
              <text x="90" y="76" text-anchor="middle"
                class="mini-score"></text>
              <text x="18" y="105" class="mini-label">-100</text>
              <text x="90" y="105" text-anchor="middle"
                class="mini-label">0</text>
              <text x="162" y="105" text-anchor="end"
                class="mini-label">+100</text>
            </svg>
          </div>
          <strong class="mini-signal"></strong>
          <span class="mini-detail"></span>
          <small class="mini-freshness"></small>
        `;

        card.querySelector(".period-title").textContent =
          nombres[clave] || clave;

        const aguja = card.querySelector(".mini-needle");
        aguja.style.transformOrigin = "90px 90px";
        aguja.style.transform = "rotate(" + valor * 0.9 + "deg)";

        card.querySelector(".mini-score").textContent =
          Number.isFinite(raw)
            ? (valor > 0 ? "+" : "") + valor.toFixed(1)
            : "--";

        const senal = card.querySelector(".mini-signal");
        senal.textContent = item.senal || "SIN SEÑAL";
        senal.className = "mini-signal " +
          (item.senal === "COMPRAR" ? "signal-buy" :
           item.senal === "VENDER" ? "signal-sell" :
           "signal-neutral");

        card.querySelector(".mini-detail").textContent =
          "RSI " + (item.rsi ?? "--") +
          " · " + (item.estado_rsi || "SIN DATO");

        const frescura = card.querySelector(".mini-freshness");
        frescura.textContent = item.dato_desactualizado
          ? "DATOS ATRASADOS" : "DATOS VIGENTES";

        frescura.style.color = item.dato_desactualizado
          ? "#ff7777" : "#65d98b";

        grid.appendChild(card);
      }

      const fallos = Object.keys(d.errores || {});
      const conexion = motor.estado();

      const etiquetas = {
        CONNECTED: "BINANCE CONECTADO",
        CONNECTING: "CONECTANDO CON BINANCE",
        RECONNECTING: "RECONECTANDO CON BINANCE",
        STOPPED: "SERVICIO DETENIDO",
        UNKNOWN: "ESTADO DESCONOCIDO"
      };

      estado.textContent =
        (etiquetas[conexion.connectionStatus] || "ESTADO DESCONOCIDO") +
        " · " + vigentes.length + " temporalidades vigentes · " +
        atrasadas + " atrasadas" +
        (fallos.length ? " · Revisar: " + fallos.join(", ") : "");
    }

    motor.suscribir(actualizar);

    const boton = document.querySelector(
      'button[onclick="obtenerAnalisisMultitemporal()"]'
    );

    if (boton) {
      boton.onclick = () => {
        const d = motor.obtenerResultado();
        if (d) actualizar(d);
        estado.textContent = d
          ? "Radar actualizado con el último dato de Binance."
          : "Esperando datos de Binance...";
      };
    }

    estado.textContent = "Conectando radar principal a Binance...";

    motor.iniciar()
      .then(actualizar)
      .catch(error => {
        estado.textContent = "Error iniciando radar Binance: " +
          error.message;
        console.error(error);
      });

    console.info("[Integración radar principal] Activa.");
  }, 100);
})();
