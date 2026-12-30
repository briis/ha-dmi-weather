/**
 * Rain radar card for the DMI Weather integration.
 *
 * Draws the integration's radar images on a bundled outline map, with play/pause,
 * a timeline and zoom. No map service or library is used. The integration loads
 * this file on all dashboards by itself.
 */

const STATIC_URL = new URL(".", import.meta.url).href;
const MIN_RADIUS_KM = 10;
const MAX_RADIUS_KM = 200;

const TEXT = {
  en: {
    play: "Play",
    pause: "Pause",
    zoom_in: "Zoom in",
    zoom_out: "Zoom out",
    reset: "Back to the location",
    time: "Time",
    latest: "latest",
    unavailable: "No current radar images",
    missing: "Choose the DMI integration's radar image entity",
    description: "Animated rain radar from DMI with timeline and zoom",
    entity: "Radar image",
    title: "Title",
    radius: "Radius at start (km)",
    autoplay: "Play automatically",
  },
  da: {
    play: "Afspil",
    pause: "Pause",
    zoom_in: "Zoom ind",
    zoom_out: "Zoom ud",
    reset: "Tilbage til stedet",
    time: "Tidspunkt",
    latest: "nyeste",
    unavailable: "Ingen aktuelle radarbilleder",
    missing: "Vælg DMI-integrationens radarbillede",
    description: "Animeret regnradar fra DMI med tidslinje og zoom",
    entity: "Radarbillede",
    title: "Titel",
    radius: "Radius ved start (km)",
    autoplay: "Afspil automatisk",
  },
};

const COLOURS = {
  dark: {
    sea: "#18202c",
    land: "#343c48",
    coast: "#687486",
    border: "#5a6474",
    text: "#dce2ea",
    halo: "rgba(24,32,44,.85)",
    home: "#ffffff",
    homeRim: "#18202c",
  },
  light: {
    sea: "#d3dfe8",
    land: "#f6f5f1",
    coast: "#9aa7b2",
    border: "#b5b5b5",
    text: "#2c333b",
    halo: "rgba(255,255,255,.85)",
    home: "#1b2430",
    homeRim: "#ffffff",
  },
};

const ICONS = {
  play: "M8,5.14V19.14L19,12.14L8,5.14Z",
  pause: "M14,19H18V5H14M6,19H10V5H6V19Z",
  plus: "M19,13H13V19H11V13H5V11H11V5H13V11H19V13Z",
  minus: "M19,13H5V11H19V13Z",
  home: "M12,8A4,4 0 0,1 16,12A4,4 0 0,1 12,16A4,4 0 0,1 8,12A4,4 0 0,1 12,8M3.05,13H1V11H3.05C3.5,6.83 6.83,3.5 11,3.05V1H13V3.05C17.17,3.5 20.5,6.83 20.95,11H23V13H20.95C20.5,17.17 17.17,20.5 13,20.95V23H11V20.95C6.83,20.5 3.5,17.17 3.05,13M12,5A7,7 0 0,0 5,12A7,7 0 0,0 12,19A7,7 0 0,0 19,12A7,7 0 0,0 12,5Z",
};

const words = (hass) =>
  TEXT[(hass?.locale?.language || hass?.language || "en").split("-")[0]] || TEXT.en;

/** Position in the radar images: oblique stereographic on WGS84 (Snyder 1987, eq. 21-27). */
export function projector(grid) {
  const p = Object.fromEntries(
    [...grid.projdef.matchAll(/\+(\w+)=(\S+)/g)].map((m) => [m[1], m[2]])
  );
  const rad = Math.PI / 180;
  const f = 1 / 298.257223563;
  const e = Math.sqrt(f * (2 - f));
  const chi = (phi) => {
    const es = e * Math.sin(phi);
    return (
      2 * Math.atan(Math.tan(Math.PI / 4 + phi / 2) * ((1 - es) / (1 + es)) ** (e / 2)) -
      Math.PI / 2
    );
  };
  const phi0 = p.lat_0 * rad;
  const lam0 = p.lon_0 * rad;
  const sin0 = Math.sin(chi(phi0));
  const cos0 = Math.cos(chi(phi0));
  const m0 = Math.cos(phi0) / Math.sqrt(1 - (e * Math.sin(phi0)) ** 2);
  const scale = (2 * 6378137 * Number(p.k || p.k_0 || 1) * m0) / cos0;
  return (lat, lon) => {
    const c = chi(lat * rad);
    const dl = lon * rad - lam0;
    const k = scale / (1 + sin0 * Math.sin(c) + cos0 * Math.cos(c) * Math.cos(dl));
    const x = k * Math.cos(c) * Math.sin(dl);
    const y = k * (cos0 * Math.sin(c) - sin0 * Math.cos(c) * Math.cos(dl));
    return [(x - grid.x0) / grid.pixel_m, (grid.y0 - y) / grid.pixel_m];
  };
}

let mapData;
const loadMap = () => {
  mapData ??= fetch(`${STATIC_URL}radar_map.json${new URL(import.meta.url).search}`)
    .then((response) => {
      if (!response.ok) throw new Error(`Map: HTTP ${response.status}`);
      return response.json();
    })
    .catch((err) => {
      mapData = undefined; // try again next time
      throw err;
    });
  return mapData;
};

const STYLE = `
  :host { display: block; }
  ha-card { overflow: hidden; height: 100%; display: flex; flex-direction: column; }
  .title { padding: 12px 16px; font-size: var(--ha-font-size-l, 16px); font-weight: 500; }
  .map { position: relative; flex: 1 1 auto; min-height: 160px; aspect-ratio: 1; }
  canvas { position: absolute; inset: 0; width: 100%; height: 100%; cursor: grab; display: block; }
  canvas.dragging { cursor: grabbing; }
  .zoom { position: absolute; top: 8px; right: 8px; display: flex; flex-direction: column; gap: 6px; }
  .credit { position: absolute; right: 6px; bottom: 4px; font-size: 11px; padding: 1px 5px;
    border-radius: 4px; color: var(--secondary-text-color);
    background: color-mix(in srgb, var(--card-background-color, #fff) 70%, transparent); }
  .message { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center;
    text-align: center; padding: 24px; color: var(--secondary-text-color);
    background: var(--card-background-color); }
  [hidden] { display: none !important; }
  button { width: 40px; height: 40px; padding: 8px; border: none; border-radius: 50%; cursor: pointer;
    color: var(--primary-text-color); background: var(--card-background-color, #fff); }
  .zoom button { box-shadow: 0 1px 4px rgba(0, 0, 0, .35); }
  button:disabled { opacity: .5; cursor: default; }
  button:focus-visible, input:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 1px; }
  svg { display: block; width: 24px; height: 24px; fill: currentColor; }
  .bar { flex: none; display: flex; align-items: center; gap: 10px; padding: 6px 14px 6px 6px; }
  .bar button { background: none; }
  .time { width: 62px; line-height: 1.15; font-variant-numeric: tabular-nums; font-weight: 500; }
  .time small { display: block; font-weight: 400; font-size: 11px; min-height: 13px;
    color: var(--secondary-text-color); }
  .time.forecast { color: var(--warning-color, #ffa600); }
  input { flex: 1; min-width: 0; height: 32px; margin: 0; background: none; cursor: pointer;
    -webkit-appearance: none; appearance: none; }
  input::-webkit-slider-runnable-track { height: 6px; border-radius: 3px; background: var(--track); }
  input::-moz-range-track { height: 6px; border-radius: 3px; background: var(--track); }
  input::-webkit-slider-thumb { -webkit-appearance: none; width: 18px; height: 18px; margin-top: -6px;
    border-radius: 50%; background: var(--primary-color); }
  input::-moz-range-thumb { width: 18px; height: 18px; border: none; border-radius: 50%;
    background: var(--primary-color); }
`;

const button = (id, icon) =>
  `<button id="${id}" type="button"><svg viewBox="0 0 24 24"><path d="${ICONS[icon]}"/></svg></button>`;

class DMIRadarCard extends HTMLElement {
  static getConfigForm() {
    const language = document.querySelector("home-assistant")?.hass;
    return {
      schema: [
        {
          name: "entity",
          required: true,
          selector: { entity: { filter: { integration: "dmi_weather", domain: "image" } } },
        },
        { name: "title", selector: { text: {} } },
        {
          name: "radius",
          selector: {
            number: { min: MIN_RADIUS_KM, max: MAX_RADIUS_KM, mode: "box", unit_of_measurement: "km" },
          },
        },
        { name: "autoplay", default: true, selector: { boolean: {} } },
      ],
      computeLabel: (field) => words(language)[field.name],
    };
  }

  static getStubConfig(hass) {
    const entity = Object.values(hass.entities || {}).find(
      (e) => e.platform === "dmi_weather" && e.entity_id.startsWith("image.")
    );
    return { entity: entity?.entity_id || "" };
  }

  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._images = new Map(); // url -> ImageBitmap
    this._frames = []; // frames with an image, oldest first
    this._index = 0;
    this._playing = false;
    this._visible = true;
  }

  setConfig(config) {
    if (config.entity && !String(config.entity).startsWith("image.")) {
      throw new Error(words(this._hass).missing);
    }
    const changed = this._config && this._config.entity !== config.entity;
    const radiusChanged = this._config && this._config.radius !== config.radius;
    this._config = config;
    if (!this._canvas) {
      this._build();
      this._playing =
        config.autoplay !== false && !matchMedia("(prefers-reduced-motion: reduce)").matches;
    }
    this._title.textContent = config.title || "";
    this._title.hidden = !config.title;
    if (changed) {
      this._info = this._view = this._stamp = undefined;
      this._images.clear();
      this._frames = [];
    } else if (radiusChanged) {
      this._view = undefined;
    }
    this._refresh();
    this._schedule();
  }

  getCardSize() {
    return 8;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: "auto" };
  }

  set hass(hass) {
    const before = this._hass;
    this._hass = hass;
    if (!this._canvas) return;
    if (before?.themes?.darkMode !== hass.themes?.darkMode) this._draw();
    if (before?.locale !== hass.locale) this._translate();
    this._refresh();
  }

  connectedCallback() {
    this._resize = new ResizeObserver(() => this._draw());
    this._resize.observe(this);
    this._seen = new IntersectionObserver(([entry]) => {
      this._visible = entry.isIntersecting;
      this._schedule();
    });
    this._seen.observe(this);
    this._onPage = () => this._schedule();
    document.addEventListener("visibilitychange", this._onPage);
    this._schedule();
  }

  disconnectedCallback() {
    this._resize?.disconnect();
    this._seen?.disconnect();
    document.removeEventListener("visibilitychange", this._onPage);
    clearTimeout(this._timer);
    clearTimeout(this._retry);
  }

  // --- page -----------------------------------------------------------------

  _build() {
    this.shadowRoot.innerHTML = `
      <style>${STYLE}</style>
      <ha-card>
        <div class="title" hidden></div>
        <div class="map">
          <canvas></canvas>
          <div class="zoom">${button("in", "plus")}${button("out", "minus")}${button("reset", "home")}</div>
          <div class="credit">© DMI</div>
          <div class="message" hidden></div>
        </div>
        <div class="bar">
          ${button("play", "play")}
          <div class="time"><span></span><small></small></div>
          <input type="range" min="0" max="0" value="0" step="1">
        </div>
      </ha-card>`;
    const find = (selector) => this.shadowRoot.querySelector(selector);
    this._title = find(".title");
    this._canvas = find("canvas");
    this._message = find(".message");
    this._play = find("#play");
    this._time = find(".time");
    this._slider = find("input");
    this._play.addEventListener("click", () => {
      this._playing = !this._playing;
      this._schedule(true);
      this._showControls();
    });
    this._slider.addEventListener("input", () => {
      this._playing = false;
      this._index = Number(this._slider.value);
      this._schedule();
      this._draw();
    });
    find("#in").addEventListener("click", () => this._zoom(1.5));
    find("#out").addEventListener("click", () => this._zoom(1 / 1.5));
    find("#reset").addEventListener("click", () => {
      this._view = undefined;
      this._draw();
    });
    this._gestures();
    this._translate();
  }

  _translate() {
    const t = words(this._hass);
    for (const [id, text] of [
      ["in", t.zoom_in],
      ["out", t.zoom_out],
      ["reset", t.reset],
    ]) {
      const element = this.shadowRoot.getElementById(id);
      element.title = text;
      element.setAttribute("aria-label", text);
    }
    this._slider.setAttribute("aria-label", t.time);
    this._showControls();
  }

  _showControls() {
    const t = words(this._hass);
    const label = this._playing ? t.pause : t.play;
    this._play.querySelector("path").setAttribute("d", ICONS[this._playing ? "pause" : "play"]);
    this._play.title = label;
    this._play.setAttribute("aria-label", label);

    const count = this._frames.length;
    this._play.disabled = this._slider.disabled = count < 2;
    this._slider.max = Math.max(0, count - 1);
    this._slider.value = this._index;
    const frame = this._frames[this._index];
    if (!frame) return;
    this._time.classList.toggle("forecast", frame.step > 0);
    const text = this._clock(frame.time);
    this._time.children[0].textContent = text;
    // Minutes from the newest measured image.
    const minutes = Math.round((frame.time - this._info.frames.filter((f) => !f.step).at(-1).time) / 60);
    const offset = minutes ? `${minutes > 0 ? "+" : "\u2212"}${Math.abs(minutes)} min` : t.latest;
    this._time.children[1].textContent = offset;
    this._slider.setAttribute("aria-valuetext", `${text}, ${offset}`);
    const measured = this._frames.filter((f) => !f.step).length - 1;
    const share = count > 1 ? (measured / (count - 1)) * 100 : 100;
    this._slider.style.setProperty(
      "--track",
      `linear-gradient(to right, var(--disabled-text-color, #9e9e9e) ${share}%, var(--warning-color, #ffa600) ${share}%)`
    );
  }

  _clock(seconds) {
    const options = { hour: "2-digit", minute: "2-digit" };
    const { time_format: format, language, time_zone: zone } = this._hass?.locale || {};
    if (format === "12" || format === "24") options.hour12 = format === "12";
    if (zone === "server" && this._hass.config?.time_zone) {
      options.timeZone = this._hass.config.time_zone;
    }
    return new Date(seconds * 1000).toLocaleTimeString(
      format === "system" ? undefined : language,
      options
    );
  }

  _showMessage(text) {
    this._message.textContent = text || "";
    this._message.hidden = !text;
  }

  // --- data -----------------------------------------------------------------

  /** Fetch the frames when the entity says that there are new ones. */
  async _refresh(retry = false) {
    if (!this._hass || !this._config) return;
    const state = this._hass.states[this._config.entity];
    if (!state) {
      this._stamp = undefined;
      this._showMessage(words(this._hass).missing);
      return;
    }
    if (state.state === "unavailable") {
      this._stamp = undefined;
      this._showMessage(words(this._hass).unavailable);
      return;
    }
    if (this._stamp === state.state && !retry) return;
    const stamp = (this._stamp = state.state);
    clearTimeout(this._retry);
    try {
      const [info, map] = await Promise.all([
        this._hass.callWS({ type: "dmi_weather/radar", entity_id: this._config.entity }),
        loadMap(),
      ]);
      if (stamp !== this._stamp) return; // newer data is on its way
      this._setInfo(info, map);
      this._showMessage("");
      await this._loadImages(info, stamp);
    } catch (err) {
      if (stamp !== this._stamp) return;
      console.warn("DMI radar card:", err);
      if (!this._frames.length) this._showMessage(words(this._hass).unavailable);
      this._retry = setTimeout(() => this._refresh(true), 30000);
    }
  }

  _setInfo(info, map) {
    const grid = JSON.stringify(info.grid);
    if (grid !== this._gridKey) {
      this._gridKey = grid;
      this._view = undefined;
      const project = projector(info.grid);
      const outline = (lines) => {
        const path = new Path2D();
        for (const line of lines) {
          for (let i = 0; i < line.length; i += 2) {
            const [x, y] = project(line[i + 1], line[i]);
            if (i) path.lineTo(x, y);
            else path.moveTo(x, y);
          }
        }
        return path;
      };
      this._map = {
        land: outline(map.land),
        lakes: outline(map.lakes),
        borders: outline(map.borders),
        cities: map.cities.map(([name, lat, lon]) => [name, ...project(lat, lon)]),
        home: project(info.latitude, info.longitude),
      };
    }
    this._info = info;
  }

  async _loadImages(info, stamp) {
    const wanted = new Set(info.frames.map((frame) => frame.url));
    for (const [url, image] of this._images) {
      if (!wanted.has(url)) {
        this._images.delete(url);
        image.close?.();
      }
    }
    this._useLoaded();
    // Newest measured image first: it is shown while the others load.
    const age = (frame) => (frame.step ? frame.step / 1000 : info.frames.at(-1).time - frame.time);
    const queue = info.frames
      .filter((frame) => !this._images.has(frame.url))
      .sort((a, b) => (a.step > 0) - (b.step > 0) || age(a) - age(b));
    let failed;
    const worker = async () => {
      while (queue.length && stamp === this._stamp) {
        const { url } = queue.shift();
        try {
          const response = await this._hass.fetchWithAuth(url);
          if (!response.ok) throw new Error(`${url}: HTTP ${response.status}`);
          const image = await createImageBitmap(await response.blob());
          if (stamp !== this._stamp) return;
          this._images.set(url, image);
          this._useLoaded();
        } catch (err) {
          failed = err;
        }
      }
    };
    await Promise.all([worker(), worker(), worker()]);
    if (failed) throw failed;
  }

  /** Frames that can be shown. Keeps the time that is shown now, if possible. */
  _useLoaded() {
    const current = this._frames[this._index];
    const atNewest = !current || current === this._newest();
    this._frames = this._info.frames.filter((frame) => this._images.has(frame.url));
    let index = -1;
    if (!atNewest || this._playing) {
      index = this._frames.findIndex((f) => f.time === current?.time && !f.step === !current?.step);
    }
    this._index = index >= 0 ? index : Math.max(0, this._frames.indexOf(this._newest()));
    this._schedule();
    this._draw();
  }

  _newest() {
    return this._frames.filter((frame) => !frame.step).at(-1);
  }

  // --- animation --------------------------------------------------------------

  _schedule(now = false) {
    clearTimeout(this._timer);
    const count = this._frames.length;
    if (!this._playing || !this._visible || document.hidden || !this.isConnected || count < 2) return;
    const frame = this._frames[this._index];
    const pause = frame === this._newest() || this._index === count - 1;
    const delay = now ? 0 : pause ? 1200 : Math.max(250, Math.min(450, 11000 / count));
    this._timer = setTimeout(() => {
      this._index = (this._index + 1) % this._frames.length;
      this._draw();
      this._schedule();
    }, delay);
  }

  // --- zoom and pan -----------------------------------------------------------

  /** Middle of the view in radar pixels, and screen pixels per radar pixel. */
  _currentView(width, height) {
    const { grid, radius_km: radius } = this._info;
    const side = Math.min(width, height) / 2;
    const scaleFor = (km) => (side * grid.pixel_m) / (km * 1000);
    if (!this._view) {
      const km = Number(this._config.radius) || radius;
      this._view = { x: this._map.home[0], y: this._map.home[1], km };
    }
    const view = this._view;
    view.km = Math.min(MAX_RADIUS_KM, Math.max(MIN_RADIUS_KM, view.km));
    // A wide card may not show more than the radar images hold.
    const scale = Math.max(scaleFor(view.km), Math.max(width, height) / grid.size);
    const clamp = (value, half) => Math.min(grid.size - half, Math.max(half, value));
    view.x = clamp(view.x, width / 2 / scale);
    view.y = clamp(view.y, height / 2 / scale);
    return { x: view.x, y: view.y, scale };
  }

  /** Zoom around a point on the map, given from its top left corner. */
  _zoom(factor, px, py) {
    if (!this._info) return;
    const { clientWidth: width, clientHeight: height } = this._canvas;
    const dx = (px ?? width / 2) - width / 2;
    const dy = (py ?? height / 2) - height / 2;
    const before = this._currentView(width, height);
    this._view.km /= factor;
    const after = this._currentView(width, height);
    this._view.x = before.x + dx / before.scale - dx / after.scale;
    this._view.y = before.y + dy / before.scale - dy / after.scale;
    this._draw();
  }

  _pan(dx, dy) {
    if (!this._info) return;
    const { scale } = this._currentView(this._canvas.clientWidth, this._canvas.clientHeight);
    this._view.x -= dx / scale;
    this._view.y -= dy / scale;
    this._draw();
  }

  _gestures() {
    const canvas = this._canvas;
    const at = (event) => {
      const box = canvas.getBoundingClientRect();
      return [event.clientX - box.left, event.clientY - box.top];
    };
    // Mouse: drag, double-click, and Ctrl/Cmd + wheel (also a trackpad pinch).
    // The plain wheel is left to scroll the dashboard.
    let last;
    canvas.addEventListener("pointerdown", (event) => {
      if (event.pointerType === "touch" || event.button) return;
      last = at(event);
      canvas.setPointerCapture(event.pointerId);
      canvas.classList.add("dragging");
    });
    canvas.addEventListener("pointermove", (event) => {
      if (!last) return;
      const point = at(event);
      this._pan(point[0] - last[0], point[1] - last[1]);
      last = point;
    });
    for (const name of ["pointerup", "pointercancel"]) {
      canvas.addEventListener(name, () => {
        last = undefined;
        canvas.classList.remove("dragging");
      });
    }
    canvas.addEventListener("dblclick", (event) => this._zoom(2, ...at(event)));
    canvas.addEventListener(
      "wheel",
      (event) => {
        if (!event.ctrlKey && !event.metaKey) return;
        event.preventDefault();
        const step = Math.max(-60, Math.min(60, event.deltaY));
        this._zoom(Math.exp(-step / 100), ...at(event));
      },
      { passive: false }
    );
    // Touch: two fingers zoom and move the map, one finger scrolls the dashboard.
    let pinch;
    const read = (event) => {
      const [a, b] = [at(event.touches[0]), at(event.touches[1])];
      return {
        x: (a[0] + b[0]) / 2,
        y: (a[1] + b[1]) / 2,
        distance: Math.max(1, Math.hypot(a[0] - b[0], a[1] - b[1])),
      };
    };
    const touch = (event) => {
      if (event.touches.length !== 2) {
        pinch = undefined;
        return;
      }
      event.preventDefault();
      event.stopPropagation();
      const now = read(event);
      if (pinch) {
        this._pan(now.x - pinch.x, now.y - pinch.y);
        this._zoom(now.distance / pinch.distance, now.x, now.y);
      }
      pinch = now;
    };
    for (const name of ["touchstart", "touchmove", "touchend", "touchcancel"]) {
      canvas.addEventListener(name, touch, { passive: false });
    }
  }

  // --- drawing ----------------------------------------------------------------

  _draw() {
    if (this._pending) return;
    this._pending = requestAnimationFrame(() => {
      this._pending = undefined;
      this._paint();
    });
  }

  _paint() {
    this._showControls();
    const canvas = this._canvas;
    const { clientWidth: width, clientHeight: height } = canvas;
    if (!this._info || !width || !height) return;
    const ratio = window.devicePixelRatio || 1;
    const [w, h] = [Math.round(width * ratio), Math.round(height * ratio)];
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
    }
    const colour = COLOURS[this._hass?.themes?.darkMode ? "dark" : "light"];
    const { x, y, scale } = this._currentView(width, height);
    const left = width / 2 - x * scale;
    const top = height / 2 - y * scale;
    const ctx = canvas.getContext("2d");

    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.fillStyle = colour.sea;
    ctx.fillRect(0, 0, width, height);
    ctx.setTransform(ratio * scale, 0, 0, ratio * scale, ratio * left, ratio * top);
    ctx.lineJoin = "round";
    ctx.lineWidth = 1 / scale;
    ctx.strokeStyle = colour.coast;
    ctx.fillStyle = colour.land;
    ctx.fill(this._map.land);
    ctx.stroke(this._map.land);
    ctx.fillStyle = colour.sea;
    ctx.fill(this._map.lakes);
    ctx.stroke(this._map.lakes);
    ctx.strokeStyle = colour.border;
    ctx.stroke(this._map.borders);
    const image = this._images.get(this._frames[this._index]?.url);
    if (image) ctx.drawImage(image, 0, 0);

    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    this._paintLabels(ctx, colour, width, height, (px, py) => [left + px * scale, top + py * scale]);
  }

  /** Town names, most important first, as many as fit; and the location. */
  _paintLabels(ctx, colour, width, height, place) {
    const [hx, hy] = place(...this._map.home);
    const taken = [
      [hx - 12, hy - 12, hx + 12, hy + 12],
      [width - 56, 0, width, 148], // the zoom buttons
      [width - 56, height - 24, width, height], // the credit
    ];
    ctx.font = `500 13px ${getComputedStyle(this).fontFamily || "sans-serif"}`;
    ctx.textBaseline = "middle";
    ctx.lineJoin = "round";
    ctx.lineWidth = 3;
    ctx.strokeStyle = colour.halo;
    ctx.fillStyle = colour.text;
    for (const [name, cx, cy] of this._map.cities) {
      const [x, y] = place(cx, cy);
      if (x < 4 || y < 10 || x > width || y > height - 10) continue;
      const end = x + 7 + ctx.measureText(name).width;
      if (end > width - 4) continue;
      const box = [x - 8, y - 13, end + 8, y + 13];
      if (taken.some((t) => box[0] < t[2] && t[0] < box[2] && box[1] < t[3] && t[1] < box[3])) {
        continue;
      }
      taken.push(box);
      ctx.beginPath();
      ctx.arc(x, y, 2.2, 0, 7);
      ctx.fill();
      ctx.strokeText(name, x + 7, y);
      ctx.fillText(name, x + 7, y);
    }
    for (const [size, style] of [
      [6, colour.homeRim],
      [3, colour.home],
    ]) {
      ctx.beginPath();
      ctx.arc(hx, hy, 6, 0, 7);
      ctx.lineWidth = size;
      ctx.strokeStyle = style;
      ctx.stroke();
    }
  }
}

// Home Assistant replaces window.customElements while it starts, and forgets elements
// that were defined before that. This file is small and is often there first, so wait
// for the app itself (hc-main is the app on a Cast device).
Promise.race(["home-assistant", "hc-main"].map((app) => customElements.whenDefined(app))).then(() => {
  if (!window.customElements.get("dmi-radar-card")) {
    window.customElements.define("dmi-radar-card", DMIRadarCard);
  }
});

window.customCards = window.customCards || [];
if (!window.customCards.some((card) => card.type === "dmi-radar-card")) {
  window.customCards.push({
    type: "dmi-radar-card",
    name: "DMI Radar",
    description: words({ language: navigator.language }).description,
    preview: true,
    documentationURL: "https://github.com/briis/ha-dmi-weather#radar-card",
  });
}
