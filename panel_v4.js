(() => {
  "use strict";

  const ARCHIVO = "https://gist.githubusercontent.com/alexvasquez9523-cmyk/5da696b8d3b7dd18aa6ae3b37e39bdc8/raw/alerta_anticipada_v4.json";
  const INTERVALO = 5000;
  const MAX_EDAD_SEGUNDOS = 180;

  const $ = id => document.getElementById(id);

  const numero = (v, decimales = 2) => {
    if (v === null || v === undefined || !Number.isFinite(Number(v))) return "--";
    return Number(v).toFixed(decimales);
  };

  const porcentaje = (v, total) => {
    if (!Number.isFinite(Number(v)) || !total) return 0;
    return Math.max(0, Math.min(100, Number(v) / total * 100));
  };

  function texto(id, valor) {
    const el = $(id);
    if (el) el.textContent = valor;
  }

  function colorAlerta(nivel) {
    const n = String(nivel || "").toUpperCase();
    if (n.includes("CONFIRMADA") || n.includes("PROXIMA")) return "#ff5573";
    if (n.includes("PREVENTIVA")) return "#f5b942";
    return "#20d997";
  }

  function mostrarConexion(nombre, datos) {
    const el = $("v4" + nombre);
    if (!el) return;

    const conectado = datos && datos.conectado === true;
    const edad = datos ? datos.segundos_sin_mensaje : null;

    el.textContent = conectado
      ? "CONECTADO"
      : "DESCONECTADO";

    el.style.color = conectado ? "#20d997" : "#ff5573";

    if (conectado && Number.isFinite(Number(edad)) && Number(edad) > 15) {
      el.textContent = "SIN MENSAJES";
      el.style.color = "#f5b942";
    }
  }

  function mostrarVentana(nombre, dato) {
    if (!dato) return;

    texto("v4" + nombre + "Pressure", numero(dato.presion));
    texto("v4" + nombre + "Trades", numero(dato.operaciones, 0));
    texto("v4" + nombre + "Coverage",
      numero(dato.cobertura_segundos, 1) + " / " +
      numero(dato.segundos, 0) + " segundos");

    texto("v4" + nombre + "Completa",
      dato.completa ? "COMPLETA" : "EN FORMACIÓN");

    const estado = $("v4" + nombre + "Completa");
    if (estado) {
      estado.style.color = dato.completa ? "#20d997" : "#f5b942";
    }

    const barra = $("v4" + nombre + "Bar");
    if (barra) {
      barra.style.width =
        porcentaje(dato.cobertura_segundos, dato.segundos) + "%";
    }
  }

  function mostrarMotivos(motivos) {
    const contenedor = $("v4Reasons");
    if (!contenedor) return;

    contenedor.replaceChildren();

    if (!Array.isArray(motivos) || motivos.length === 0) {
      const p = document.createElement("p");
      p.textContent = "Sin motivos adicionales.";
      contenedor.appendChild(p);
      return;
    }

    motivos.forEach(motivo => {
      const p = document.createElement("p");
      p.textContent = "• " + motivo;
      contenedor.appendChild(p);
    });
  }

  function actualizar(data) {
    const alerta = data.alerta || {};
    const micro = data.microanalisis || {};
    const ventanas = data.ventanas || {};
    const conexiones = data.conexiones || {};

    texto("v4Signal", alerta.nivel || "SIN DATOS");
    texto("v4Index", numero(alerta.indice_fuerza_senal, 0) + " / 100");
    texto("v4Technical", numero(alerta.puntuacion_tecnica, 0));

    const senal = $("v4Signal");
    if (senal) senal.style.color = colorAlerta(alerta.nivel);

    texto("v4Pressure30", numero(micro.presion_30s));
    texto("v4Acceleration", numero(micro.aceleracion));
    texto("v4Variation", numero(micro.variacion_precio_pct) + "%");
    texto("v4Divergence", micro.divergencia || "Sin datos");

    mostrarVentana("1m", ventanas["1m"]);
    mostrarVentana("5m", ventanas["5m"]);
    mostrarVentana("15m", ventanas["15m"]);

    mostrarConexion("Binance", conexiones.BINANCE);
    mostrarConexion("Coinbase", conexiones.COINBASE);
    mostrarConexion("Kraken", conexiones.KRAKEN);

    mostrarMotivos(alerta.motivos);

    const fecha = Date.parse(data.actualizado_utc || "");
    const edad = Number.isFinite(fecha)
      ? Math.max(0, (Date.now() - fecha) / 1000)
      : Infinity;

    texto("v4Updated",
      Number.isFinite(fecha)
        ? new Date(fecha).toLocaleString()
        : "Fecha no disponible");

    const estado = $("v4Freshness");
    if (estado) {
      if (edad <= MAX_EDAD_SEGUNDOS) {
        estado.textContent = "DATOS RECIENTES · " + Math.round(edad) + " s";
        estado.style.color = "#20d997";
      } else {
        estado.textContent = "DATOS ATRASADOS · " +
          (Number.isFinite(edad) ? Math.round(edad) + " s" : "SIN FECHA");
        estado.style.color = "#ff5573";
      }
    }

    texto("v4Note",
      data.nota || "Indicadores experimentales; no son probabilidades.");
  }



  const ARCHIVO_PROYECCION = "https://gist.githubusercontent.com/alexvasquez9523-cmyk/5da696b8d3b7dd18aa6ae3b37e39bdc8/raw/proyeccion_24h.json";
  const ARCHIVO_EVALUACIONES = "./data/evaluaciones_24h.jsonl";
  const evaluacionesPorObjetivo = new Map();
  let proyeccionActual = null;

  function dinero(valor) {
    if (valor === null || valor === undefined || !Number.isFinite(Number(valor))) {
      return "--";
    }
    return "$" + Number(valor).toLocaleString("en-US", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2
    });
  }

  function dibujarGrafico(filas, base) {
    const svg = $("v4ProjectionChart");
    if (!svg) return;

    const ns = "http://www.w3.org/2000/svg";
    const valores = [base];

    filas.forEach(f => valores.push(
      Number(f.precio_estimado_usd),
      Number(f.rango_estimado_min_usd),
      Number(f.rango_estimado_max_usd)
    ));

    if (!valores.every(Number.isFinite)) {
      svg.replaceChildren();
      return;
    }

    const minimo = Math.min(...valores);
    const maximo = Math.max(...valores);
    const margen = Math.max((maximo - minimo) * 0.12, base * 0.001);
    const inferior = minimo - margen;
    const superior = maximo + margen;
    const x = i => 45 + (i / 24) * 910;
    const y = v => 285 - ((v - inferior) / (superior - inferior)) * 245;

    const crear = (tag, attrs) => {
      const el = document.createElementNS(ns, tag);
      Object.entries(attrs).forEach(([k, v]) =>
        el.setAttribute(k, String(v))
      );
      return el;
    };

    svg.replaceChildren();

    [0, 0.5, 1].forEach(t => {
      const yy = 40 + t * 245;
      svg.appendChild(crear("line", {
        x1: 45, y1: yy, x2: 955, y2: yy,
        stroke: "#40536b", "stroke-width": 1,
        "stroke-dasharray": "4 6"
      }));
    });

    const puntosMin = filas.map((f, i) =>
      `${x(i + 1)},${y(Number(f.rango_estimado_min_usd))}`
    );
    const puntosMax = filas.map((f, i) =>
      `${x(i + 1)},${y(Number(f.rango_estimado_max_usd))}`
    ).reverse();

    svg.appendChild(crear("polygon", {
      points: puntosMax.concat(puntosMin).join(" "),
      fill: "#8da3bd", opacity: "0.20"
    }));

    svg.appendChild(crear("line", {
      x1: 45, y1: y(base), x2: 955, y2: y(base),
      stroke: "#f5b942", "stroke-width": 2,
      "stroke-dasharray": "8 6"
    }));

    const linea = filas.map((f, i) =>
      `${i === 0 ? "M" : "L"} ${x(i + 1)} ${y(Number(f.precio_estimado_usd))}`
    ).join(" ");

    svg.appendChild(crear("path", {
      d: linea, fill: "none", stroke: "#38c9ff",
      "stroke-width": 4, "stroke-linecap": "round",
      "stroke-linejoin": "round"
    }));

    filas.forEach((f, i) => {
      svg.appendChild(crear("circle", {
        cx: x(i + 1), cy: y(Number(f.precio_estimado_usd)),
        r: 4, fill: "#38c9ff"
      }));
    });

    [1, 6, 12, 18, 24].forEach(h => {
      const t = crear("text", {
        x: x(h), y: 315, fill: "#8da3bd",
        "font-size": 13, "text-anchor": "middle"
      });
      t.textContent = `${h}h`;
      svg.appendChild(t);
    });

    const etiqueta = crear("text", {
      x: 48, y: 23, fill: "#f5b942", "font-size": 13
    });
    etiqueta.textContent = `Referencia: ${dinero(base)}`;
    svg.appendChild(etiqueta);
  }

  function mostrarProyeccion(data) {
    const filas = Array.isArray(data.proyecciones) ? data.proyecciones : [];
    const cuerpo = $("v4ProjectionRows");
    const base = Number(data.precio_referencia_observado_usd);

    texto("v4ProjectionBase", dinero(base));
    texto("v4ProjectionUpdated",
      "Actualizada: " + (data.actualizado_utc
        ? new Date(data.actualizado_utc).toLocaleString()
        : "fecha no disponible"));

    const estado = $("v4ProjectionStatus");
    if (estado) {
      estado.textContent = data.estado || "SIN ESTADO";
      estado.style.color = data.estado === "OK" ? "#20d997" : "#f5b942";
    }

    const valida = data.estado === "OK" &&
      filas.length === 24 &&
      Number.isFinite(base) && base > 0 &&
      filas.every(f => [
        f.hora, f.precio_estimado_usd,
        f.rango_estimado_min_usd,
        f.rango_estimado_max_usd
      ].every(v => Number.isFinite(Number(v))));

    if (!valida) {
      texto("v4Projection24", "--");
      if (cuerpo) {
        cuerpo.replaceChildren();
        const tr = document.createElement("tr");
        const td = document.createElement("td");
        td.colSpan = 6;
        td.textContent = "Proyección no disponible o datos insuficientes.";
        tr.appendChild(td);
        cuerpo.appendChild(tr);
      }
      const svg = $("v4ProjectionChart");
      if (svg) svg.replaceChildren();
      texto("v4ProjectionNote", "Esperando una proyección válida.");
      return;
    }

    const h24 = filas.find(f => Number(f.hora) === 24);
    texto("v4Projection24", h24 ? dinero(h24.precio_estimado_usd) : "--");

    const baseEl = $("v4ProjectionBase");
    if (baseEl) baseEl.dataset.valor = String(base);

    dibujarGrafico(filas, base);

    if (cuerpo) {
      cuerpo.replaceChildren();

      filas.forEach(f => {
        const tr = document.createElement("tr");
        const valores = [
          f.hora + " h",
          f.objetivo_utc
            ? new Date(f.objetivo_utc).toLocaleString()
            : "--",
          dinero(f.precio_estimado_usd),
          dinero(f.rango_estimado_min_usd),
          dinero(f.rango_estimado_max_usd),
          (() => {
            const timestamp = Math.floor(Date.parse(f.objetivo_utc || "") / 1000);
            const evaluacion = evaluacionesPorObjetivo.get(timestamp);
            const real = f.precio_real_observado_usd ??
              evaluacion?.precio_real_usd;
            return real == null ? "Pendiente" : dinero(real);
          })()
        ];

        valores.forEach((valor, i) => {
          const td = document.createElement("td");
          td.textContent = valor;
          td.style.padding = "9px 7px";
          td.style.borderBottom = "1px solid rgba(148,163,184,.2)";
          if (i === 2) td.style.color = "#38c9ff";
          tr.appendChild(td);
        });

        if (Number(f.hora) === 24) {
          tr.style.fontWeight = "bold";
          tr.style.background = "rgba(32,217,151,.10)";
        }
        cuerpo.appendChild(tr);
      });
    }

    texto("v4ProjectionNote",
      (data.metodo || "Modelo experimental.") +
      " · Rangos orientativos, no probabilidades ni garantías. Solo informativo.");
  }

  function actualizarPrecioVivo() {
    const precioEl = $("v4ProjectionLivePrice");
    const diferenciaEl = $("v4ProjectionDifference");
    if (!precioEl || !diferenciaEl) return;

    if (typeof precioBTC === "undefined" ||
        !Number.isFinite(Number(precioBTC)) ||
        Number(precioBTC) <= 0) {
      precioEl.textContent = "Esperando mercado...";
      diferenciaEl.textContent = "Diferencia frente a referencia: --";
      return;
    }

    const actual = Number(precioBTC);
    precioEl.textContent = dinero(actual);

    if (typeof precioEnVivo !== "undefined" && precioEnVivo) {
      precioEl.style.color = "#20d997";
      precioEl.title = "Precio recibido por WebSocket de Binance";
    } else {
      precioEl.style.color = "#f5b942";
      precioEl.title = "Precio de respaldo";
    }

    const base = Number($("v4ProjectionBase")?.dataset.valor);
    if (!Number.isFinite(base) || base <= 0) {
      diferenciaEl.textContent = "Diferencia frente a referencia: --";
      return;
    }

    const diferencia = actual - base;
    const porcentaje = (diferencia / base) * 100;
    const signo = diferencia >= 0 ? "+" : "";
    diferenciaEl.textContent =
      `Diferencia frente a referencia: ${signo}${dinero(diferencia)} (${signo}${porcentaje.toFixed(2)}%)`;
    diferenciaEl.style.color = diferencia >= 0 ? "#20d997" : "#ff5573";
  }

  async function cargarProyeccion() {
    try {
      const respuesta = await fetch(
        ARCHIVO_PROYECCION + "?t=" + Date.now(),
        { cache: "no-store" }
      );

      if (!respuesta.ok) throw new Error("HTTP " + respuesta.status);
      const data = await respuesta.json();
      proyeccionActual = data;
      mostrarProyeccion(data);
    } catch (error) {
      texto("v4ProjectionStatus", "NO DISPONIBLE");
      texto("v4ProjectionUpdated", "No se pudo cargar proyeccion_24h.json");
      console.warn("[PROYECCION V4]", error.message);
    }
  }


  async function cargarEvaluaciones() {
    const cuerpo = $("v4EvaluationRows");
    if (!cuerpo) return;

    try {
      const respuesta = await fetch(
        ARCHIVO_EVALUACIONES + "?t=" + Date.now(),
        { cache: "no-store" }
      );

      if (!respuesta.ok) {
        throw new Error("HTTP " + respuesta.status);
      }

      const contenido = await respuesta.text();

      const registros = contenido
        .split(/\r?\n/)
        .filter(linea => linea.trim())
        .map(linea => {
          try {
            return JSON.parse(linea);
          } catch {
            return null;
          }
        })
        .filter(e => {
          if (!e) return false;
          return [
            e.hora_proyectada,
            e.precio_estimado_usd,
            e.precio_real_usd,
            e.objetivo_timestamp
          ].every(v => Number.isFinite(Number(v)));
        })
        .sort((a, b) =>
          Number(b.objetivo_timestamp) - Number(a.objetivo_timestamp)
        );

      evaluacionesPorObjetivo.clear();
      registros.forEach(e => {
        evaluacionesPorObjetivo.set(
          Number(e.objetivo_timestamp),
          e
        );
      });

      if (proyeccionActual) {
        mostrarProyeccion(proyeccionActual);
      }

      cuerpo.replaceChildren();

      if (!registros.length) {
        const tr = document.createElement("tr");
        const td = document.createElement("td");
        td.colSpan = 5;
        td.textContent = "Aún no hay evaluaciones históricas registradas.";
        tr.appendChild(td);
        cuerpo.appendChild(tr);
      }

      registros.forEach(e => {
        const tr = document.createElement("tr");
        const error = Number(
          e.error_absoluto_pct ?? Math.abs(Number(e.error_pct))
        );

        const valores = [
          Number(e.hora_proyectada) + " h",
          e.objetivo_utc
            ? new Date(e.objetivo_utc).toLocaleString()
            : "--",
          dinero(e.precio_estimado_usd),
          dinero(e.precio_real_usd),
          Number.isFinite(error) ? error.toFixed(4) + "%" : "--"
        ];

        valores.forEach((valor, i) => {
          const td = document.createElement("td");
          td.textContent = valor;
          td.style.padding = "9px 7px";
          td.style.borderBottom = "1px solid rgba(148,163,184,.2)";
          if (i === 4) td.style.color = "#f5b942";
          tr.appendChild(td);
        });

        cuerpo.appendChild(tr);
      });

      texto(
        "v4EvaluationNote",
        "Evaluaciones históricas completadas: " + registros.length +
        ". El error mostrado es absoluto y porcentual."
      );

    } catch (error) {
      cuerpo.replaceChildren();
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 5;
      td.textContent = "Aún no hay evaluaciones publicadas o no se pudo cargar el archivo.";
      tr.appendChild(td);
      cuerpo.appendChild(tr);

      texto(
        "v4EvaluationNote",
        "Esperando el archivo de evaluaciones históricas."
      );
      console.warn("[EVALUACIONES V4]", error.message);
    }
  }

  async function cargar() {
    try {
      const respuesta = await fetch(
        ARCHIVO + "?t=" + Date.now(),
        { cache: "no-store" }
      );

      if (!respuesta.ok) {
        throw new Error("HTTP " + respuesta.status);
      }

      const data = await respuesta.json();

      if (String(data.version) !== "4.0") {
        throw new Error("Versión de datos V4 no reconocida");
      }

      actualizar(data);
    } catch (error) {
      texto("v4Freshness", "NO SE PUDIERON CARGAR LOS DATOS");
      const estado = $("v4Freshness");
      if (estado) estado.style.color = "#ff5573";

      console.warn("[RADAR V4]", error.message);
    }
  }

  cargar();
  setInterval(cargar, INTERVALO);

  cargarProyeccion();
  setInterval(cargarProyeccion, 60000);
  cargarEvaluaciones();
  setInterval(cargarEvaluaciones, 60000);
  actualizarPrecioVivo();
  setInterval(actualizarPrecioVivo, 1000);
})();
