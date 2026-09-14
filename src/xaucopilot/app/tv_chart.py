"""Candlestick chart drawn by Streamlit itself. No iframe."""

from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

from xaucopilot.config import WIB


def render_chart(
    df: pd.DataFrame,
    *,
    title: str,
    style: str = "candle",
    lines: list[dict] | None = None,
    decision_time: pd.Timestamp | None = None,
    markers: list[dict] | None = None,
    show_ema: bool = False,
    height: int = 560,
) -> None:
    del markers  # price path is the picture; markers were iframe-only
    if df is None or df.empty:
        st.warning("Tidak ada bar untuk chart.")
        return
    view = df.copy()
    view["datetime"] = pd.to_datetime(view["datetime"])
    if view["datetime"].dt.tz is None:
        view["datetime"] = view["datetime"].dt.tz_localize("UTC")
    view["datetime"] = view["datetime"].dt.tz_convert(WIB)
    view["up"] = view["close"] >= view["open"]
    if decision_time is not None:
        cut = pd.Timestamp(decision_time)
        if cut.tzinfo is None:
            cut = cut.tz_localize("UTC")
        view["after"] = view["datetime"] > cut.tz_convert(WIB)
    else:
        view["after"] = False
    view["tone"] = "down"
    view.loc[view["up"], "tone"] = "up"
    view.loc[view["after"], "tone"] = "reveal"

    st.caption(title)
    zoom = alt.selection_interval(bind="scales")
    color = alt.Color(
        "tone:N",
        scale=alt.Scale(domain=["up", "down", "reveal"], range=["#26a69a", "#ef5350", "#f5c542"]),
        legend=None,
    )
    base = alt.Chart(view).encode(
        x=alt.X("datetime:T", title=None, axis=alt.Axis(format="%d %H:%M", labelFlush=False)),
        color=color,
    )
    wick = base.mark_rule().encode(y=alt.Y("low:Q", title=None, scale=alt.Scale(zero=False)), y2="high:Q")
    body = base.mark_bar(size=7 if style != "bar" else 3).encode(y="open:Q", y2="close:Q")
    layers = [wick, body]
    if show_ema and len(view) >= 5:
        ema = view["close"].astype(float).ewm(span=20, adjust=False).mean()
        ema_df = view[["datetime"]].copy()
        ema_df["ema"] = ema
        layers.append(
            alt.Chart(ema_df).mark_line(color="#f5c542", strokeWidth=1.2).encode(x="datetime:T", y="ema:Q")
        )
    for line in lines or []:
        if line.get("price") is None:
            continue
        layers.append(
            alt.Chart(pd.DataFrame({"price": [float(line["price"])]}))
            .mark_rule(color=line.get("color") or "#787b86", strokeDash=[5, 3])
            .encode(y="price:Q")
        )
    if decision_time is not None:
        mark = view.loc[view["after"] == False, "datetime"]
        if not mark.empty:
            layers.append(
                alt.Chart(pd.DataFrame({"datetime": [mark.iloc[-1]]}))
                .mark_rule(color="#f5c542", strokeWidth=1)
                .encode(x="datetime:T")
            )
    chart = (
        alt.layer(*layers)
        .add_params(zoom)
        .properties(height=height, background="#131722")
        .configure_view(strokeWidth=0)
        .configure_axis(labelColor="#d1d4dc", gridColor="#1e222d", domainColor="#2a2e39", titleColor="#d1d4dc")
        .configure_axisY(orient="right")
    )
    st.altair_chart(chart, use_container_width=True)
