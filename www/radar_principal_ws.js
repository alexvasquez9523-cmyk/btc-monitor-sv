(() => {
  "use strict";

  if (window.BTCRadarPrincipalWS) return;

  const API = "https://data-api.binance.vision/api/v3/klines";
  const MAX_EDAD = {
    "1min": 5, "5min": 20, "15min": 60,
    "1h": 240, "4h": 960, "24h": 240,
    "1sem": 14400, "1mes": 64800, "1ano": 4320
  };

  const PERIODOS = {
    "1min": ["1m", 300, 1, 5],
    "5min": ["5m", 300, 2, 5],
    "15min": ["15m", 300, 3, 5],
    "1h": ["1h", 300, 4, 5],
    "4h": ["4h", 300, 5, 5],
    "24h": ["1h", 300, 6, 24],
    "1sem": ["1w", 104, 7, 4],
    "1mes": ["1M", 60, 8, 3],
    "1ano": ["1d", 400, 9, 30]
  };

  const INTERVALOS = ["1m", "5m", "15m", "1h", "4h", "1d", "1w", "1M"];
  const velas = {};
  const errores = {};
  const listeners = new Set();

  let socket = null;
  let iniciado = false;
  let detenido = false;
  let reintento = 0;
  let temporizador = null;
  let sincronizando = false;
  let conexionEstablecida = false;
  let precioActual = null;
  let precioActualUTC = null;
  let ultimoResultado = null;
  let receptorNativo = null;
  let receptorEstadoNativo = null;
  let estadoConexionNativa = "UNKNOWN";
  let modoNativo = false;

  function ema(valores, periodo) {
    const factor = 2 / (periodo + 1);
    const resultado = [valores[0]];

    for (const valor of valores.slice(1)) {
      resultado.push(
        valor * factor + resultado[resultado.length - 1] * (1 - factor)
      );
    }
    return resultado;
  }

  function calcularRSI(precios, periodo = 14) {
    const cambios = [];
    for (let i = 1; i < precios.length; i++) {
      cambios.push(precios[i] - precios[i - 1]);
    }

    const ganancias = cambios.map(x => Math.max(x, 0));
    const perdidas = cambios.map(x => Math.max(-x, 0));

    let ganancia = ganancias.slice(0, periodo).reduce((a, b) => a + b, 0) / periodo;
    let perdida = perdidas.slice(0, periodo).reduce((a, b) => a + b, 0) / periodo;

    for (let i = periodo; i < cambios.length; i++) {
      ganancia = (ganancia * (periodo - 1) + ganancias[i]) / periodo;
      perdida = (perdida * (periodo - 1) + perdidas[i]) / periodo;
    }

    if (perdida === 0) return ganancia > 0 ? 100 : 50;
    if (ganancia === 0) return 0;

    const rs = ganancia / perdida;
    return 100 - 100 / (1 + rs);
  }

  function limitar(valor, minimo, maximo) {
    return Math.max(minimo, Math.min(maximo, valor));
  }

  function convertirVela(k) {
    return {
      fecha: Number(k[0]),
      apertura: Number(k[1]),
      maximo: Number(k[2]),
      minimo: Number(k[3]),
      cierre: Number(k[4]),
      volumen: Number(k[5]),
      cierre_fecha: Number(k[6])
    };
  }

  function guardarVela(intervalo, vela) {
    if (!velas[intervalo]) velas[intervalo] = [];

    const lista = velas[intervalo];
    const ultimo = lista.length - 1;

    if (ultimo >= 0 && lista[ultimo].fecha === vela.fecha) {
      lista[ultimo] = vela;
      return;
    }

    if (ultimo < 0 || lista[ultimo].fecha < vela.fecha) {
      lista.push(vela);
    } else {
      let izquierda = 0;
      let derecha = ultimo;

      while (izquierda <= derecha) {
        const medio = Math.floor((izquierda + derecha) / 2);

        if (lista[medio].fecha === vela.fecha) {
          lista[medio] = vela;
          return;
        }

        if (lista[medio].fecha < vela.fecha) izquierda = medio + 1;
        else derecha = medio - 1;
      }

      lista.splice(izquierda, 0, vela);
    }

    const maximo = intervalo === "1w" ? 104 :
      intervalo === "1M" ? 60 :
      intervalo === "1d" ? 400 : 300;

    if (lista.length > maximo) {
      lista.splice(0, lista.length - maximo);
    }
  }

  async function cargarHistorial(intervalo) {
    const config = Object.values(PERIODOS).find(x => x[0] === intervalo);
    const limite = config[1];

    const url = API + "?symbol=BTCUSDT&interval=" +
      encodeURIComponent(intervalo) + "&limit=" + limite;

    const respuesta = await fetch(url, { cache: "no-store" });
    if (!respuesta.ok) throw new Error("Binance HTTP " + respuesta.status);

    const datos = await respuesta.json();
    if (!Array.isArray(datos)) throw new Error("Respuesta inválida");

    const ahora = Date.now();
    velas[intervalo] = datos
      .map(convertirVela)
      .filter(v =>
        Number.isFinite(v.cierre) &&
        Number.isFinite(v.volumen) &&
        v.cierre_fecha <= ahora
      );

    if (velas[intervalo].length < 50) {
      throw new Error("Historial insuficiente: " + intervalo);
    }
  }

  function analizarPeriodo(nombre, config) {
    const [intervalo, , peso, momentumBarras] = config;
    const lista = velas[intervalo] || [];

    if (lista.length < 50) {
      throw new Error("Historial insuficiente: " + lista.length);
    }

    const precios = lista.map(v => v.cierre);
    const volumenes = lista.map(v => v.volumen);
    const rapida = ema(precios, 12);
    const lenta = ema(precios, 26);
    const macdLinea = rapida.map((v, i) => v - lenta[i]);
    const senalMacd = ema(macdLinea, 9);

    const rsi = calcularRSI(precios);
    const precio = precios.at(-1);
    const ema20 = ema(precios, 20).at(-1);
    const ema50 = ema(precios, 50).at(-1);
    const macd = macdLinea.at(-1);
    const macdSenal = senalMacd.at(-1);
    const histograma = macd - macdSenal;

    if (precios.length <= momentumBarras) {
      throw new Error("Barras insuficientes para momentum");
    }

    const precioAnterior = precios[precios.length - 1 - momentumBarras];
    const momentum = (precio / precioAnterior - 1) * 100;
    const volumenActual = volumenes.at(-1);
    const volumenMedio = volumenes.slice(-21, -1).reduce((a, b) => a + b, 0) / 20;
    const relacionVolumen = volumenMedio ? volumenActual / volumenMedio : 1;

    let estadoRSI = "NEUTRAL";
    let puntuacionRSI = 0;

    if (rsi >= 70) estadoRSI = "SOBRECOMPRA";
    else if (rsi <= 30) estadoRSI = "SOBREVENTA";
    else puntuacionRSI = limitar((rsi - 50) * 0.4, -8, 8);

    let puntuacion = 0;
    puntuacion += precio > ema20 ? 15 : -15;
    puntuacion += ema20 > ema50 ? 15 : -15;
    puntuacion += histograma > 0 ? 25 : -25;
    puntuacion += puntuacionRSI;
    puntuacion += limitar(momentum * 4, -15, 15);

    if (relacionVolumen > 1.2) {
      if (momentum > 0) puntuacion += 10;
      else if (momentum < 0) puntuacion -= 10;
    }

    puntuacion = Number(limitar(puntuacion, -100, 100).toFixed(2));

    const senal = puntuacion >= 30 ? "COMPRAR" :
      puntuacion <= -30 ? "VENDER" : "NEUTRO";

    const ultima = lista.at(-1);
    const antiguedad = Math.max(0, (Date.now() - ultima.cierre_fecha) / 60000);

    return {
      nombre,
      intervalo,
      horizonte_barras_momentum: momentumBarras,
      precio_usd: Number(precio.toFixed(2)),
      precio_cierre_temporalidad_usd: Number(precio.toFixed(2)),
      puntuacion,
      senal,
      rsi: Number(rsi.toFixed(2)),
      estado_rsi: estadoRSI,
      macd: Number(macd.toFixed(4)),
      macd_senal: Number(macdSenal.toFixed(4)),
      ema20: Number(ema20.toFixed(2)),
      ema50: Number(ema50.toFixed(2)),
      momentum_pct: Number(momentum.toFixed(2)),
      volumen_actual: Number(volumenActual.toFixed(6)),
      volumen_medio: Number(volumenMedio.toFixed(6)),
      relacion_volumen: Number(relacionVolumen.toFixed(2)),
      soporte: Number(Math.min(...lista.slice(-20).map(v => v.minimo)).toFixed(2)),
      resistencia: Number(Math.max(...lista.slice(-20).map(v => v.maximo)).toFixed(2)),
      velas_utilizadas: lista.length,
      ultima_vela_utc: new Date(ultima.fecha).toISOString(),
      cierre_vela_utc: new Date(ultima.cierre_fecha).toISOString(),
      antiguedad_minutos: Number(antiguedad.toFixed(2)),
      limite_antiguedad_minutos: MAX_EDAD[nombre],
      dato_desactualizado: antiguedad > MAX_EDAD[nombre],
      peso_consenso: peso
    };
  }

  function calcular() {
    const resultados = {};
    const fallos = {};

    for (const [nombre, config] of Object.entries(PERIODOS)) {
      try {
        resultados[nombre] = analizarPeriodo(nombre, config);
      } catch (error) {
        fallos[nombre] = error.message;
      }
    }

    const validos = Object.values(resultados).filter(r => !r.dato_desactualizado);
    if (!validos.length) return null;

    const totalPesos = validos.reduce((s, r) => s + r.peso_consenso, 0);
    const consenso = Number((
      validos.reduce((s, r) => s + r.puntuacion * r.peso_consenso, 0) / totalPesos
    ).toFixed(2));

    const senal = consenso >= 30 ? "COMPRAR" :
      consenso <= -30 ? "VENDER" : "NEUTRO";

    const atrasadas = Object.keys(resultados).filter(k => resultados[k].dato_desactualizado);

    const ahora = new Date().toISOString();
    const precio = precioActual || Object.values(resultados)[0].precio_usd;

    for (const resultado of Object.values(resultados)) {
      resultado.precio_actual_usd = Number(precio.toFixed(2));
      resultado.precio_usd = Number(precio.toFixed(2));
      resultado.precio_actual_utc = precioActualUTC || ahora;
    }

    const salida = {
      proyecto: "BTC MONITOR SV",
      activo: "Bitcoin",
      simbolo: "BTC",
      fuente_principal: "Binance WebSocket",
      precio_actual_usd: Number(precio.toFixed(2)),
      precio_actual_utc: precioActualUTC || ahora,
      consenso_puntuacion: consenso,
      senal_general: senal,
      temporalidades_calculadas: Object.keys(resultados).length,
      temporalidades_esperadas: 9,
      temporalidades_validas_consenso: validos.length,
      temporalidades_desactualizadas: atrasadas,
      resultados,
      errores: fallos,
      actualizado_utc: ahora,
      nota: "Puntuación técnica experimental. No representa una probabilidad ni garantiza resultados."
    };

    ultimoResultado = salida;
    listeners.forEach(fn => {
      try { fn(salida); } catch (e) { console.error(e); }
    });

    return salida;
  }

  async function sincronizarHistorialReciente() {
    if (sincronizando) return;
    sincronizando = true;

    try {
      const unicos = [...new Set(Object.values(PERIODOS).map(c => c[0]))];

      const tareas = await Promise.allSettled(unicos.map(async intervalo => {
        const url = API + "?symbol=BTCUSDT&interval=" +
          encodeURIComponent(intervalo) + "&limit=5";

        const respuesta = await fetch(url, { cache: "no-store" });
        if (!respuesta.ok) {
          throw new Error("Binance HTTP " + respuesta.status);
        }

        const datos = await respuesta.json();
        if (!Array.isArray(datos)) {
          throw new Error("Respuesta inválida: " + intervalo);
        }

        const ahora = Date.now();

        for (const dato of datos) {
          const vela = convertirVela(dato);

          if (
            Number.isFinite(vela.cierre) &&
            Number.isFinite(vela.volumen) &&
            vela.cierre_fecha <= ahora
          ) {
            guardarVela(intervalo, vela);
          }
        }

        delete errores[intervalo];
      }));

      tareas.forEach((resultado, i) => {
        if (resultado.status === "rejected") {
          errores[unicos[i]] = resultado.reason.message;
          console.warn(
            "[Radar principal] No se pudo recuperar " + unicos[i],
            resultado.reason
          );
        }
      });
    } finally {
      sincronizando = false;
    }
  }

  function procesarMensajeBinance(entrada) {
try {
        const mensaje = typeof entrada === "string" ? JSON.parse(entrada) : entrada;
        const datos = mensaje.data;
        if (!datos) return;

        if (datos.e === "24hrTicker") {
          const p = Number(datos.c);
          if (Number.isFinite(p) && p > 0) {
            precioActual = p;
            precioActualUTC = new Date().toISOString();
            if (ultimoResultado) {
              ultimoResultado.precio_actual_usd = p;
              ultimoResultado.precio_actual_utc = precioActualUTC;
              for (const r of Object.values(ultimoResultado.resultados)) {
                r.precio_usd = p;
                r.precio_actual_usd = p;
                r.precio_actual_utc = precioActualUTC;
              }
              listeners.forEach(fn => {
                try { fn(ultimoResultado); } catch (e) { console.error(e); }
              });
            }
          }
          return;
        }

        if (datos.e !== "kline" || !datos.k || !datos.k.x) return;

        const intervalo = datos.k.i;
        if (!INTERVALOS.includes(intervalo)) return;

        guardarVela(intervalo, convertirVela([
          datos.k.t, datos.k.o, datos.k.h, datos.k.l,
          datos.k.c, datos.k.v, datos.k.T
        ]));

        calcular();
      } catch (error) {
        console.error("[Radar principal] Error procesando mensaje:", error);
      }
  }

function conectar() {
    if (detenido) return;

    const streams = INTERVALOS.map(i => "btcusdt@kline_" + i);
    streams.push("btcusdt@ticker");

    socket = new WebSocket(
      "wss://stream.binance.com:9443/stream?streams=" + streams.join("/")
    );

    socket.onopen = () => {
      reintento = 0;
      console.info("[Radar principal] WebSocket conectado a Binance");

      if (conexionEstablecida) {
        sincronizarHistorialReciente().then(() => {
          if (!detenido) calcular();
        });
      } else {
        conexionEstablecida = true;
      }
    };

    socket.onmessage = evento => {
      procesarMensajeBinance(evento.data);
    };
    socket.onerror = () => {
      if (socket) socket.close();
    };

    socket.onclose = () => {
      socket = null;
      if (detenido) return;

      const espera = Math.min(30000, 2000 * Math.pow(2, reintento++));
      console.warn("[Radar principal] Reconexión en", espera, "ms");
      clearTimeout(temporizador);
      temporizador = setTimeout(conectar, espera);
    };
  }

  async function iniciar() {
    if (iniciado) return ultimoResultado;
    iniciado = true;
    detenido = false;

    const unicos = [...new Set(Object.values(PERIODOS).map(c => c[0]))];

    const cargas = await Promise.allSettled(unicos.map(cargarHistorial));

    cargas.forEach((resultado, i) => {
      if (resultado.status === "rejected") {
        errores[unicos[i]] = resultado.reason.message;
        console.error("[Radar principal] Historial", unicos[i], resultado.reason);
      }
    });

    const disponibles = unicos.filter(i => velas[i] && velas[i].length >= 50);
    if (!disponibles.length) {
      iniciado = false;
      throw new Error("No se pudo descargar historial suficiente de Binance");
    }

    const capacitor = window.Capacitor;
    const plugin = capacitor && capacitor.Plugins &&
      capacitor.Plugins.BtcMarket;

    if (
      capacitor &&
      typeof capacitor.isNativePlatform === "function" &&
      capacitor.isNativePlatform()
    ) {
      if (!plugin) {
        iniciado = false;
        throw new Error("No se encontró el complemento nativo BtcMarket");
      }

      try {
        modoNativo = true;

        receptorNativo = await plugin.addListener("marketData", evento => {
          if (evento && evento.payload) {
            procesarMensajeBinance(evento.payload);
          }
        });

        receptorEstadoNativo = await plugin.addListener("marketStatus", evento => {
          if (evento && evento.status) {
            estadoConexionNativa = evento.status;
            if (ultimoResultado) {
              listeners.forEach(fn => {
                try { fn(ultimoResultado); } catch (e) {
                  console.error(e);
                }
              });
            }
          }
        });
        estadoConexionNativa = "CONNECTING";
        await plugin.start();

        const estadoNativo = await plugin.status();
        estadoConexionNativa =
          estadoNativo.connectionStatus || estadoConexionNativa;

        if (estadoNativo.ticker) {
          procesarMensajeBinance(estadoNativo.ticker);
        }

        for (const mensaje of Object.values(estadoNativo.klines || {})) {
          procesarMensajeBinance(mensaje);
        }

        console.info("[Radar principal] Servicio nativo Binance activo.");
      } catch (error) {
        if (receptorNativo) {
          receptorNativo.remove();
          receptorNativo = null;
        }

        if (receptorEstadoNativo) {
          receptorEstadoNativo.remove();
          receptorEstadoNativo = null;
        }

        estadoConexionNativa = "UNKNOWN";
        plugin.stop().catch(() => {});
        modoNativo = false;
        iniciado = false;
        throw error;
      }
    } else {
      modoNativo = false;
      conectar();
    }

    return calcular();
  }

  function detener() {
    detenido = true;
    iniciado = false;
    clearTimeout(temporizador);
    if (socket) {
      const anterior = socket;
      socket = null;
      anterior.close();
    }

    estadoConexionNativa = "STOPPED";

    if (receptorEstadoNativo) {
      receptorEstadoNativo.remove();
      receptorEstadoNativo = null;
    }

    if (receptorNativo) {
      receptorNativo.remove();
      receptorNativo = null;
    }

    if (modoNativo) {
      const plugin = window.Capacitor &&
        window.Capacitor.Plugins &&
        window.Capacitor.Plugins.BtcMarket;

      if (plugin) {
        plugin.stop().catch(error =>
          console.error("[Radar principal] Error deteniendo servicio:", error)
        );
      }

      modoNativo = false;
    }
}

  window.BTCRadarPrincipalWS = {
    iniciar,
    detener,
    suscribir(fn) {
      if (typeof fn !== "function") throw new TypeError("Se requiere una función");
      listeners.add(fn);
      if (ultimoResultado) fn(ultimoResultado);
      return () => listeners.delete(fn);
    },
    obtenerResultado() {
      return ultimoResultado;
    },
    estado() {
      return {
        iniciado,
        conectado: modoNativo
          ? estadoConexionNativa === "CONNECTED"
          : !!socket && socket.readyState === WebSocket.OPEN,
        connectionStatus: modoNativo
          ? estadoConexionNativa
          : socket && socket.readyState === WebSocket.OPEN
            ? "CONNECTED"
            : socket && socket.readyState === WebSocket.CONNECTING
              ? "CONNECTING"
              : iniciado ? "RECONNECTING" : "STOPPED",
        modoNativo,
        precio: precioActual,
        intervalos: Object.fromEntries(
          INTERVALOS.map(i => [i, velas[i] ? velas[i].length : 0])
        ),
        errores: { ...errores }
      };
    }
  };

  console.info("[Radar principal] Módulo independiente cargado. Aún no iniciado.");
})();
