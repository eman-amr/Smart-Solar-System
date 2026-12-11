
"""
app.py - Smart Solar Energy Management System (Interactive Dashboard)
Run: python -m streamlit run app.py
"""
import time

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from controller import (
    controller_step, next_state, reason, STATES, SOC_LOW, TEMP_HIGH,
    SOC_RECOVER, TEMP_RECOVER
)
import notifier
from notifier import notify

st.set_page_config(
    page_title="Smart Solar EMS",
    page_icon="☀️",
    layout="wide"
)

rerun = getattr(st, "rerun", None) or st.experimental_rerun

COLORS = {
    "CHARGING": "#22c55e",
    "DISCHARGING": "#3b82f6",
    "IDLE": "#eab308",
    "EMERGENCY": "#ef4444"
}

ICONS = {
    "CHARGING": "✅",
    "DISCHARGING": "🔋",
    "IDLE": "⏸️",
    "EMERGENCY": "🚨"
}

PRESETS = {
    "☀️ Sunny Day": dict(solar=900, load=350, temp=30),
    "☁️ Cloudy Day": dict(solar=150, load=350, temp=25),
    "⚡ High Load": dict(solar=500, load=1100, temp=35),
    "🔋 Low Battery": dict(solar=50, load=400, temp=30, soc=12.0),
}

TG_LOG = {
    "sent": "alert sent ✅",
    "failed": "alert FAILED",
    "off": "alerts off (no secrets.toml)",
    "cooldown": "skipped (cooldown)"
}


def tg_status(status):
    """Log text for a Telegram result, with Telegram's own reason on failure."""
    msg = TG_LOG[status]
    if status == "failed" and notifier.last_error:
        msg += f" → {notifier.last_error}"
    return msg

st.markdown("""
<style>
.block-container{padding-top:1.2rem}
.card{background:#0b1730;border:1px solid #1e3a5f;border-radius:14px;padding:14px 18px;margin-bottom:10px}
.title{font-size:34px;font-weight:800;text-align:center;margin:0}
.sub{text-align:center;color:#94a3b8;margin-bottom:8px}
.flow{display:grid;grid-template-columns:1fr .8fr 1fr .8fr 1fr;align-items:center;text-align:center;gap:6px}
.node{background:#0f1f3d;border:1px solid #1e3a5f;border-radius:14px;padding:10px}
.ic{font-size:44px;line-height:1.1}
.arrow{font-weight:700;font-size:13px}
.big{font-size:30px;font-weight:800}
.row{display:flex;justify-content:space-between;padding:6px 0;border-bottom:1px solid #1e3a5f}
.bar{height:8px;background:#1e293b;border-radius:6px;overflow:hidden;margin:4px 0 8px}
.log{font-size:13.5px;padding:3px 0}
.panel{height:440px;overflow-y:auto}
</style>
""", unsafe_allow_html=True)


# ---------------- State ----------------

def reset():
    ss = st.session_state

    ss.minute, ss.soc, ss.mode = 0, 50.0, "IDLE"
    ss.history, ss.log, ss.resp_ms = [], [], []
    ss.transitions, ss.emergencies = 0, 0
    ss.running = False

    # Prevent repeated custom alerts
    ss.custom_soc_alert_active = False
    ss.custom_temp_alert_active = False


if "minute" not in st.session_state:
    reset()

for k, v in {
    "solar": 350,
    "load": 200,
    "temp": 32
}.items():
    st.session_state.setdefault(k, v)


def clock():
    m = 6 * 60 + st.session_state.minute
    return f"{(m // 60) % 24:02d}:{m % 60:02d}"


def add_log(color, text):
    ss = st.session_state
    ss.log.insert(0, (clock(), color, text))
    ss.log = ss.log[:40]


def apply_preset(name):
    p = PRESETS[name]
    ss = st.session_state

    ss.solar = p["solar"]
    ss.load = p["load"]
    ss.temp = p["temp"]

    if "soc" in p:
        ss.soc = p["soc"]

    add_log("#a78bfa", f"User → Station: scenario {name}")


def test_alert():
    status = notify(
        "🧪 Test alert from Smart Solar Dashboard. Telegram is connected!",
        force=True
    )

    add_log(
        "#a78bfa",
        f"Control → Telegram: test {tg_status(status)}"
    )


# ---------------- Custom Telegram Alerts ----------------

def check_custom_alerts(battery_soc, temperature):
    ss = st.session_state

    soc_limit = ss.custom_soc_limit
    temp_limit = ss.custom_temp_limit

    # Battery alert
    if battery_soc <= soc_limit:

        if not ss.custom_soc_alert_active:
            message = (
                "🔋 CUSTOM BATTERY ALERT\n"
                f"Battery level: {battery_soc:.1f}%\n"
                f"Your alert limit: {soc_limit}%\n"
                f"Time: {clock()}"
            )

            status = notify(message, force=True)

            add_log(
                "#ef4444",
                f"Battery alert → Telegram: {tg_status(status)}"
            )

            ss.custom_soc_alert_active = True

    else:
        # Allow a new alert after recovery
        ss.custom_soc_alert_active = False

    # Temperature alert
    if temperature >= temp_limit:

        if not ss.custom_temp_alert_active:
            message = (
                "🌡️ CUSTOM TEMPERATURE ALERT\n"
                f"Battery temperature: {temperature}°C\n"
                f"Your alert limit: {temp_limit}°C\n"
                f"Time: {clock()}"
            )

            status = notify(message, force=True)

            add_log(
                "#ef4444",
                f"Temperature alert → Telegram: {tg_status(status)}"
            )

            ss.custom_temp_alert_active = True

    else:
        # Allow a new alert after temperature decreases
        ss.custom_temp_alert_active = False


# ---------------- Mode changes + EMERGENCY alerts ----------------

def report_transition(old_mode, new_mode, why, soc):
    """Log a mode change and send the EMERGENCY / RECOVERED message."""
    ss = st.session_state

    ss.transitions += 1

    add_log(
        "#eab308",
        f"Control → Solar Station: switch {old_mode} → {new_mode}"
    )

    if new_mode == "EMERGENCY":

        ss.emergencies += 1

        status = notify(
            "🚨 EMERGENCY: Smart Solar System\n"
            f"Time: {clock()}\n"
            f"Reason: {why}\n"
            f"Battery SOC: {soc:.1f}%\n"
            f"Temperature: {ss.temp}°C\n"
            f"Solar: {ss.solar} W | Load: {ss.load} W",
            force=True
        )

        add_log("#ef4444", f"Control → Telegram: {tg_status(status)}")

    elif old_mode == "EMERGENCY":

        status = notify(
            "✅ RECOVERED: Smart Solar System\n"
            f"Time: {clock()}\n"
            f"System is back to {new_mode}\n"
            f"Battery SOC: {soc:.1f}% | Temperature: {ss.temp}°C",
            force=True
        )

        add_log(
            "#22c55e",
            f"Control → Telegram: recovery {tg_status(status)}"
        )


def instant_emergency_check():
    """
    Enter / leave EMERGENCY immediately when a slider or preset
    changes, without waiting for Advance. Time and SOC do not move;
    normal CHARGING / DISCHARGING / IDLE changes still happen on a step.
    """
    ss = st.session_state

    new_mode = next_state(ss.mode, ss.solar, ss.load, ss.soc, ss.temp)

    entering = new_mode == "EMERGENCY" and ss.mode != "EMERGENCY"
    leaving = ss.mode == "EMERGENCY" and new_mode != "EMERGENCY"

    if entering or leaving:
        why = reason(new_mode, ss.solar, ss.load, ss.soc, ss.temp)
        report_transition(ss.mode, new_mode, why, ss.soc)
        ss.mode = new_mode


# ---------------- Simulation ----------------

def advance(n=1):
    ss = st.session_state

    for _ in range(n):

        add_log(
            "#22c55e",
            f"Solar Station → Control: PV={ss.solar}W, "
            f"Load={ss.load}W, SOC={ss.soc:.1f}%, T={ss.temp}°C"
        )

        t0 = time.perf_counter()

        r = controller_step(
            ss.mode,
            ss.solar,
            ss.load,
            ss.soc,
            ss.temp
        )

        ss.resp_ms.append(
            (time.perf_counter() - t0) * 1000
        )

        if r["mode"] != ss.mode:

            report_transition(
                ss.mode, r["mode"], r["reason"], r["battery_soc"]
            )

        else:

            add_log(
                "#3b82f6",
                f"Control → Solar Station: keep {r['mode']}"
            )

        ss.mode = r["mode"]
        ss.soc = r["battery_soc"]

        # Check custom alerts on every simulation step
        check_custom_alerts(ss.soc, ss.temp)

        ss.minute += 1
        r["minute"] = ss.minute
        ss.history.append(r)


# ---------------- Sidebar: Simulation Controls ----------------

sb = st.sidebar

sb.header("⚙️ Simulation Controls")

sb.slider(
    "☀️ Solar Power (W)",
    0, 1500,
    step=10,
    key="solar"
)

sb.slider(
    "🏠 House Load (W)",
    0, 1500,
    step=10,
    key="load"
)

sb.slider(
    "🌡️ Battery Temperature (°C)",
    0, 70,
    step=1,
    key="temp"
)


# ---------------- Scenario Presets ----------------

sb.subheader("Scenario Presets")

for name in PRESETS:
    sb.button(
        name,
        on_click=apply_preset,
        args=(name,),
        use_container_width=True
    )


# ---------------- Custom Alert Settings ----------------

sb.divider()

sb.subheader("🔔 Custom Telegram Alert Limits")

sb.slider(
    "🔋 Alert if battery is at/below (%)",
    5,
    80,
    value=25,
    step=1,
    key="custom_soc_limit"
)

sb.slider(
    "🌡️ Alert if temperature is at/above (°C)",
    25,
    70,
    value=45,
    step=1,
    key="custom_temp_limit"
)

sb.caption(
    "Custom and EMERGENCY alerts fire instantly when a value changes, "
    "and are also checked on every simulation step."
)


# ---------------- Simulation Buttons ----------------

sb.divider()

sb.button(
    "▶️ Advance 1 Minute",
    on_click=advance,
    type="primary",
    use_container_width=True
)

sb.button(
    "⏩ Advance 10 Minutes",
    on_click=advance,
    args=(10,),
    use_container_width=True
)

sb.checkbox(
    "🔴 Live Simulation (1 min / second)",
    key="running"
)

sb.button(
    "🔄 Reset Simulation",
    on_click=reset,
    use_container_width=True
)

sb.divider()

sb.button(
    "📲 Send Test Telegram Alert",
    on_click=test_alert,
    use_container_width=True
)


# ---------------- Current System Data ----------------

ss = st.session_state

# Check custom alerts on every rerun too, so moving a slider or
# picking a preset alerts immediately (not only after Advance / Live).
# The *_alert_active flags stop the same alert from repeating.
if not ss.running:
    instant_emergency_check()
    check_custom_alerts(ss.soc, ss.temp)

cur = (
    ss.history[-1]
    if ss.history and ss.history[-1]["mode"] == ss.mode
    else controller_step(
        ss.mode,
        ss.solar,
        ss.load,
        ss.soc,
        ss.temp
    )
)

mode = cur["mode"]
mcol = COLORS[cur["mode"]]


# ---------------- Header ----------------

live = "🟢 Live" if ss.running else "⚪ Paused"

st.markdown(
    f'<p class="title">☀️ Smart Solar Energy Management System</p>'
    f'<p class="sub">Hybrid Automaton Based Simulation · '
    f'Time {clock()} · {live}</p>',
    unsafe_allow_html=True
)


# ---------------- Row 1: Energy Flow + System State ----------------

c1, c2 = st.columns([2.2, 1])


def arrow(active, text, color):
    c = color if active else "#334155"

    return (
        f'<div class="arrow" style="color:{c}">'
        f'{text}<br><span style="font-size:30px">➜</span></div>'
    )


to_house = (
    cur["solar_to_house"] +
    cur["discharging_power"]
)

if cur["charging_power"] > 0:

    batt_txt = f"⬇ Charging {cur['charging_power']:.0f} W"
    batt_col = "#22c55e"

elif cur["discharging_power"] > 0:

    batt_txt = f"⬆ Discharging {cur['discharging_power']:.0f} W"
    batt_col = "#3b82f6"

else:

    batt_txt = "No battery flow"
    batt_col = "#64748b"


unmet = (
    f'<div style="color:#ef4444;font-weight:700">'
    f'Unmet: {cur["unmet_load"]:.0f} W</div>'
    if cur["unmet_load"] > 0
    else ""
)


with c1:

    st.markdown(f"""
<div class="card"><div class="flow">
  <div></div><div></div>
  <div class="node"><div class="ic">📡</div>Central Control Station<br>
       <span style="color:#94a3b8;font-size:12px">⇅ data / commands</span></div>
  <div></div><div></div>

  <div class="node"><div class="ic">☀️</div><b>Solar Panel</b><br>{cur['solar_power']:.0f} W</div>
  {arrow(cur['solar_power'] > 0, f"{cur['solar_power']:.0f} W", "#22c55e")}
  <div class="node" style="border:2px solid {mcol}"><div class="ic">🧠</div><b>Hybrid Controller</b><br>
       <span style="color:{mcol};font-weight:700">{mode}</span></div>
  {arrow(to_house > 0, f"{to_house:.0f} W", "#22c55e")}
  <div class="node"><div class="ic">🏠</div><b>House Load</b><br>{cur['house_load']:.0f} W{unmet}</div>

  <div></div><div></div>
  <div class="arrow" style="color:{batt_col}">{batt_txt}</div>
  <div></div><div></div>

  <div></div><div></div>
  <div class="node"><div class="ic">🔋</div><b>Battery</b><br>{cur['battery_soc']:.1f} %</div>
  <div></div><div></div>
</div></div>
""", unsafe_allow_html=True)


with c2:

    net = cur["solar_power"] - cur["house_load"]

    soc_col = (
        "#ef4444"
        if cur["battery_soc"] < SOC_LOW
        else "#22c55e"
    )

    st.markdown(f"""
<div class="card" style="border:2px solid {mcol}">
  <div style="color:#94a3b8">System State</div>
  <div class="big" style="color:{mcol}">{ICONS[mode]} {mode}</div>
  <div style="color:#cbd5e1;margin-bottom:10px">{cur['reason']}</div>
  <div class="row"><span>🔋 Battery SOC</span><b>{cur['battery_soc']:.1f} %</b></div>
  <div class="bar"><div style="width:{cur['battery_soc']:.1f}%;height:100%;background:{soc_col}"></div></div>
  <div class="row"><span>🌡️ Temperature</span><b>{cur['temperature']} °C</b></div>
  <div class="row" style="border:none"><span>⚡ Net Power</span><b>{net:+.0f} W</b></div>
</div>
""", unsafe_allow_html=True)


# ---------------- Row 2: Charts ----------------

df = pd.DataFrame(ss.history)


def style(fig, title, ytitle):

    fig.update_layout(
        template="plotly_dark",
        title=title,
        height=290,
        margin=dict(l=10, r=10, t=45, b=10),
        paper_bgcolor="#0b1730",
        plot_bgcolor="#0b1730",
        legend=dict(orientation="h", y=1.12, x=0),
        xaxis_title="Time (min)",
        yaxis_title=ytitle
    )

    return fig


g1, g2, g3 = st.columns(3)

if df.empty:

    st.info(
        "Press ▶️ Advance 1 Minute or turn on "
        "Live Simulation to start drawing the charts."
    )

else:

    f1 = go.Figure()

    f1.add_scatter(
        x=df["minute"],
        y=df["solar_power"],
        name="Solar Power",
        line=dict(color="#facc15")
    )

    f1.add_scatter(
        x=df["minute"],
        y=df["house_load"],
        name="House Load",
        line=dict(color="#3b82f6")
    )

    g1.plotly_chart(
        style(f1, "⚡ Solar Power vs Load", "Power (W)"),
        use_container_width=True
    )

    f2 = go.Figure()

    f2.add_scatter(
        x=df["minute"],
        y=df["battery_soc"],
        name="SOC",
        line=dict(color="#22c55e")
    )

    f2.add_hline(
        y=SOC_LOW,
        line_dash="dash",
        line_color="#ef4444",
        annotation_text=f"Emergency {SOC_LOW}%"
    )

    f2.update_yaxes(range=[0, 100])

    g2.plotly_chart(
        style(f2, "🔋 Battery SOC Over Time", "SOC (%)"),
        use_container_width=True
    )

    pct = (
        df["mode"]
        .value_counts(normalize=True)
        .reindex(STATES, fill_value=0) * 100
    )

    f3 = go.Figure(
        go.Bar(
            x=pct.index,
            y=pct.values,
            marker_color=[COLORS[s] for s in STATES],
            text=[f"{v:.0f}%" for v in pct.values],
            textposition="outside"
        )
    )

    f3.update_yaxes(range=[0, 110])

    g3.plotly_chart(
        style(
            f3,
            "📊 System Modes",
            "Time (%)"
        ).update_layout(xaxis_title=""),
        use_container_width=True
    )


# ---------------- Row 3: Automaton, Log, Evaluation ----------------

a1, a2, a3 = st.columns([1.3, 1.2, 1])


with a1:

    pos = {
        "CHARGING": (0.5, 0.82),
        "IDLE": (0.13, 0.5),
        "DISCHARGING": (0.87, 0.5),
        "EMERGENCY": (0.5, 0.18)
    }

    sub = {
        "CHARGING": "(Es > L)",
        "DISCHARGING": "(Es < L)",
        "IDLE": "(Batt Full / Es = L)",
        "EMERGENCY": f"(SOC < {SOC_LOW}% || T > {TEMP_HIGH}°C)"
    }

    edges = [
        ("IDLE", "CHARGING", "Es>L", 0.5),
        ("CHARGING", "IDLE", "SOC=100%", 0.5),
        ("CHARGING", "DISCHARGING", "Es<L", 0.5),
        ("DISCHARGING", "CHARGING", "Es>L", 0.5),
        ("IDLE", "DISCHARGING", "Es<L", 0.28),
        ("IDLE", "EMERGENCY", "T>50", 0.5),
        ("DISCHARGING", "EMERGENCY", "SOC<15 || T>50", 0.5),
        ("CHARGING", "EMERGENCY", "T>50", 0.65),
        ("EMERGENCY", "CHARGING", f"T≤{TEMP_RECOVER} & Es>L", 0.65),
        ("EMERGENCY", "DISCHARGING", f"SOC≥{SOC_RECOVER} & T≤{TEMP_RECOVER}", 0.5)
    ]

    fa = go.Figure()

    for a, b, lab, t in edges:

        (x0, y0), (x1, y1) = pos[a], pos[b]

        dx, dy = x1 - x0, y1 - y0
        length = (dx * dx + dy * dy) ** 0.5

        ox = -dy / length * 0.03
        oy = dx / length * 0.03

        fa.add_annotation(
            x=x1 + ox,
            y=y1 + oy,
            ax=x0 + ox,
            ay=y0 + oy,
            xref="x",
            yref="y",
            axref="x",
            ayref="y",
            text="",
            showarrow=True,
            arrowhead=3,
            arrowsize=1.2,
            arrowwidth=1.5,
            arrowcolor="#64748b",
            standoff=34,
            startstandoff=34
        )

        fa.add_annotation(
            x=x0 + dx * t + ox * 2.5,
            y=y0 + dy * t + oy * 2.5,
            text=lab,
            showarrow=False,
            font=dict(size=10, color="#94a3b8"),
            bgcolor="#0b1730"
        )

    for s, (x, y) in pos.items():

        active = s == mode

        fa.add_annotation(
            x=x,
            y=y,
            showarrow=False,
            text=f"<b>{s}</b><br><span style='font-size:11px'>{sub[s]}</span>",
            font=dict(color="white", size=14),
            bgcolor=COLORS[s] if active else "#1e293b",
            bordercolor="white" if active else COLORS[s],
            borderwidth=3 if active else 1.5,
            borderpad=8
        )

    fa.update_xaxes(visible=False, range=[-0.05, 1.05])
    fa.update_yaxes(visible=False, range=[0, 1])

    fa.update_layout(
        title="⚙️ Hybrid Automaton: States & Transitions",
        height=440,
        template="plotly_dark",
        margin=dict(l=10, r=10, t=45, b=10),
        paper_bgcolor="#0b1730",
        plot_bgcolor="#0b1730",
        showlegend=False
    )

    st.plotly_chart(fa, use_container_width=True)


# ---------------- Communication Log ----------------

with a2:

    rows = "".join(
        f'<div class="log"><span style="color:{c}">●</span> '
        f'<b>{t}</b> {m}</div>'
        for t, c, m in ss.log[:12]
    ) or "<div class='log'>No messages yet.</div>"

    st.markdown(
        f'<div class="card panel"><b>📡 Communication Log</b><br><br>{rows}</div>',
        unsafe_allow_html=True
    )


# ---------------- Evaluation Results ----------------

with a3:

    if df.empty:

        used = 0.0
        unmet_wh = 0.0
        self_suff = 100.0

    else:

        used = (
            df["solar_to_house"].sum() +
            df["charging_power"].sum()
        ) / 60

        unmet_wh = df["unmet_load"].sum() / 60
        load_wh = df["house_load"].sum() / 60

        self_suff = (
            100 * (1 - unmet_wh / load_wh)
            if load_wh
            else 100.0
        )

    avg_ms = (
        sum(ss.resp_ms) / len(ss.resp_ms)
        if ss.resp_ms
        else 0.0
    )

    if self_suff >= 95 and ss.emergencies == 0:

        perf = "Excellent ✅"
        pc = "#22c55e"

    elif self_suff >= 80:

        perf = "Good 👍"
        pc = "#eab308"

    else:

        perf = "Needs Improvement ⚠️"
        pc = "#ef4444"

    st.markdown(f"""
<div class="card panel"><b>🏆 Evaluation Results</b><br><br>
  <div class="row"><span>Solar Energy Used</span><b>{used / 1000:.2f} kWh</b></div>
  <div class="row"><span>Unmet Energy</span><b>{unmet_wh:.1f} Wh</b></div>
  <div class="row"><span>Load Covered</span><b>{self_suff:.1f} %</b></div>
  <div class="row"><span>Mode Transitions</span><b>{ss.transitions}</b></div>
  <div class="row"><span>Controller Response</span><b>{avg_ms:.3f} ms</b></div>
  <div class="row" style="border:none"><span>Emergency Events</span><b>{ss.emergencies}</b></div>
  <div style="margin-top:10px;border:2px solid {pc};border-radius:10px;padding:8px;text-align:center">
    System Performance: <b style="color:{pc}">{perf}</b></div>
</div>
""", unsafe_allow_html=True)


# ---------------- Live Mode ----------------

if ss.running:

    time.sleep(1)
    advance()
    rerun()
