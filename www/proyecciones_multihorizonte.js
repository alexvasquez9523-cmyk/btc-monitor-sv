(() => {
  "use strict";

  const FUENTE =
    "https://alexvasquez9523-cmyk.github.io/btc-monitor-sv/analysis_multitemporal.json";

  const INTERVALO = 60000;

  const PERIODOS = [
    { id: "1h", nombre: "1 HORA", descripcion: "Corto plazo", factorMomentum: 0.08, factorPuntuacion: 0.0015, limite: 0.015 },
    { id: "1sem", nombre: "7 DÍAS", descripcion: "Proyección semanal", factorMomentum: 0.12, factorPuntuacion: 0.006, limite: 0.06 },
    { id: "1mes", nombre: "1 MES", descripcion: "Mediano plazo", factorMomentum: 0.12, factorPuntuacion: 0.008, limite: 0.10 },
    { id: "1ano", nombre: "1 AÑO", descripcion: "Largo plazo", factorMomentum: 0.10, factorPuntuacion: 0.012, limite: 0.20 }
  ];

  const $ = id => document.getElementById(id);

  function crearPanel() {
    if ($("proyeccionesMultihorizonte")) return;

    const referencia = $("v4EvaluationNote");
    if (!referencia) {
      console.warn("[MULTIHORIZONTE] No se encontró el panel V4.");
      return;
    }

    const encabezado = referencia.previousElementSibling;
    const panel = document.createElement("section");
    panel.id = "proyeccionesMultihorizonte";
    panel.className = "v4-multihorizonte";

    const titulo = document.createElement("h4");
    titulo.textContent = "🔭 Proyecciones BTC · 1 hora a 1 año";

    const aviso = document.createElement("p");
    aviso.className = "muted";
    aviso.textContent =
      "Escenarios técnicos experimentales. Representan posibilidades, no certezas ni probabilidades garantizadas.";

    const estado = document.createElement("p");
    estado.id = "multiProyEstado";
    estado.className = "muted";
    estado.textContent = "Esperando datos del mercado...";

    const grid = document.createElement("div");
    grid.id = "multiProyGrid";
    grid.className = "multi-proy-grid";

    panel.append(titulo, aviso, estado, grid);

    if (encabezado && encabezado.tagName === "H4") {
      encabezado.parentNode.insertBefore(panel, encabezado);
    } else {
      referencia.parentNode.insertBefore(panel, referencia);
    }

    const estilo = document.createElement("style");
    estilo.textContent = `
      .multi-proy-grid {
        display:grid;
        grid-template-columns:repeat(2,minmax(0,1fr));
        gap:12px;
        margin:14px 0;
      }
      .multi-proy-card {
        min-width:0;
        padding:14px;
        border:1px solid var(--border);
        border-radius:12px;
        background:linear-gradient(145deg,#172a43,#0d1c30);
      }
      .multi-proy-card small {
        display:block;
        color:var(--muted);
        margin-bottom:7px;
      }
      .multi-proy-card strong {
        display:block;
        font-size:19px;
        overflow-wrap:anywhere;
      }
      .multi-proy-card .multi-proy-signal {
        margin:9px 0;
        font-size:15px;
      }
      .multi-proy-detail {
        margin-top:9px;
        font-size:12px;
        line-height:1.8;
        color:var(--muted);
        overflow-wrap:anywhere;
      }
      .multi-proy-stale {
        color:#ff5573 !important;
      }
      .multi-proy-fresh {
        color:#20d997 !important;
      }
      @media(max-width:600px) {
        .multi-proy-grid { grid-template-columns:1fr 1fr; }
        .multi-proy-card { padding:10px; }
        .multi-proy-card strong { font-size:16px; }
      }
    `;
    document.head.appendChild(estilo);
  }

  function formato(valor, decimales = 2) {
    const n = Number(valor);
    if (valor === null || valor === undefined || !Number.isFinite(n)) {
      return "--";
    }
    return n.toLocaleString("en-US", {
      minimumFractionDigits: decimales,
      maximumFractionDigits: decimales
    });
  }

  function calcularPrecioEstimado(precioActual, d, periodo, atrasado) {
    const precio = Number(precioActual);
    const momentum = Number(d.momentum_pct);
    const puntuacion = Number(d.puntuacion);

    if (
      atrasado ||
      !Number.isFinite(precio) || precio <= 0 ||
      !Number.isFinite(momentum) ||
      !Number.isFinite(puntuacion)
    ) {
      return null;
    }

    const movimiento =
      momentum * periodo.factorMomentum +
      puntuacion * periodo.factorPuntuacion;

    const ajuste = Math.max(
      -periodo.limite,
      Math.min(periodo.limite, movimiento / 100)
    );

    return precio * (1 + ajuste);
  }

  function mostrar(data) {
    const grid = $("multiProyGrid");
    const estado = $("multiProyEstado");
    if (!grid || !estado) return;

    const resultados = data.resultados || {};
    grid.replaceChildren();

    PERIODOS.forEach(periodo => {
      const d = resultados[periodo.id];
      const tarjeta = document.createElement("article");
      tarjeta.className = "multi-proy-card";

      const nombre = document.createElement("small");
      nombre.textContent = periodo.nombre + " · " + periodo.descripcion;
      tarjeta.appendChild(nombre);

      if (!d) {
        const error = document.createElement("strong");
        error.textContent = "SIN DATOS";
        tarjeta.appendChild(error);
        grid.appendChild(tarjeta);
        return;
      }

      const senal = document.createElement("strong");
      senal.className = "multi-proy-signal";
      senal.textContent = d.senal || "SIN SEÑAL";

      const puntuacion = document.createElement("strong");
      puntuacion.textContent =
        "Puntuación: " + formato(d.puntuacion);

      const detalles = document.createElement("div");
      detalles.className = "multi-proy-detail";
      detalles.textContent =
        "RSI: " + formato(d.rsi) +
        " · Momentum: " + formato(d.momentum_pct) + "%" +
        "\nSoporte: $" + formato(d.soporte) +
        "\nResistencia: $" + formato(d.resistencia);

      const frescura = document.createElement("small");
      const atrasado =
        d.dato_desactualizado === true ||
        data.temporalidades_desactualizadas?.includes(periodo.id);

      frescura.className = atrasado
        ? "multi-proy-stale"
        : "multi-proy-fresh";

      frescura.textContent = atrasado
        ? "DATOS DESACTUALIZADOS"
        : "Datos vigentes según el motor";

      const estimacion = calcularPrecioEstimado(
        data.precio_actual_usd, d, periodo, atrasado
      );
      const precioEstimado = document.createElement("strong");
      precioEstimado.className = "multi-proy-estimado";
      precioEstimado.textContent = estimacion === null
        ? "Precio promedio estimado: --"
        : "Precio promedio estimado: $" + formato(estimacion);

      tarjeta.append(senal, puntuacion, precioEstimado, detalles, frescura);
      grid.appendChild(tarjeta);
    });

    const precio = formato(data.precio_actual_usd);
    const fecha = data.actualizado_utc || "Sin fecha";

    estado.textContent =
      "BTC de referencia: $" + precio +
      " · Actualizado: " + fecha +
      " · Fuente: " + (data.fuente_principal || "No especificada");
  }

  async function actualizar() {
    try {
      const respuesta = await fetch(
        FUENTE + "?t=" + Date.now(),
        { cache: "no-store" }
      );

      if (!respuesta.ok) {
        throw new Error("HTTP " + respuesta.status);
      }

      const data = await respuesta.json();
      mostrar(data);
    } catch (error) {
      const estado = $("multiProyEstado");
      if (estado) {
        estado.textContent =
          "No se pudieron actualizar las proyecciones: " + error.message;
      }
      console.warn("[MULTIHORIZONTE]", error);
    }
  }

  function iniciar() {
    crearPanel();
    actualizar();
    setInterval(actualizar, INTERVALO);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", iniciar, { once: true });
  } else {
    iniciar();
  }
})();
