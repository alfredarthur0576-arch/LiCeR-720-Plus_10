"""Printable report content (HTML that the app turns into a PDF)."""
from datetime import datetime
from html import escape

from .markets import edge, fair_odds, verdict

Y = "#FFD400"
DISCLAIMER = ("Probabilities come from a statistical model built on past results. "
              "They are estimates, not guarantees. In tests on past matches, selections the "
              "model liked still lost money on average, so use this as a second opinion only "
              "and never stake money you cannot afford to lose.")


def _th(text):
    return f'<th style="background-color:{Y}; color:#000000;" align="left">{escape(str(text))}</th>'


def _td(text, align="left", bold=False):
    t = escape(str(text))
    if bold:
        t = f"<b>{t}</b>"
    return f'<td align="{align}">{t}</td>'


def _head(title, subtitle):
    return (f'<h1 style="color:#000000;">LiCeR-<span style="color:#E10600;">720+</span> &nbsp;{escape(title)}</h1>'
            f'<p style="color:#555555;">{escape(subtitle)}</p>'
            f'<hr style="border-color:{Y};"/>')


def match_html(pred, rows, match_date):
    """rows: list of dicts with group, label, prob, odds (or None)."""
    sub = (f'{pred["league"]}  |  {match_date}  |  generated '
           f'{datetime.now().strftime("%d %b %Y %H:%M")}')
    h = [_head(f'{pred["home"]} vs {pred["away"]}', sub)]
    h.append(
        f'<p><b>Expected goals:</b> {pred["lam_h"]:.2f} - {pred["lam_a"]:.2f} &nbsp; '
        f'<b>Expected corners:</b> {pred["exp_corners"]:.1f} &nbsp; '
        f'<b>Expected cards:</b> {pred["exp_cards"]:.1f} &nbsp; '
        f'<b>Data confidence:</b> {escape(pred["confidence"])}</p>')
    h.append('<table border="1" cellspacing="0" cellpadding="4" width="100%">')
    h.append("<tr>" + _th("Market") + _th("Pick") + _th("Model %") + _th("Fair odds")
             + _th("Your odds") + _th("Edge") + _th("Note") + "</tr>")
    last = None
    for r in rows:
        if r["group"] != last:
            h.append(f'<tr><td colspan="7" style="background-color:#222222; color:{Y};">'
                     f'<b>{escape(r["group"])}</b></td></tr>')
            last = r["group"]
        e = edge(r["prob"], r["odds"]) if r.get("odds") else None
        h.append("<tr>" + _td(r["group"]) + _td(r["label"]) + _td(f'{r["prob"]*100:.1f}%', "right")
                 + _td(f"{fair_odds(r['prob']):.2f}" if r["prob"] > 0.0005 else "-", "right")
                 + _td(f'{r["odds"]:.2f}' if r.get("odds") else "", "right")
                 + _td(f"{e*100:+.1f}%" if e is not None else "", "right")
                 + _td(verdict(e)) + "</tr>")
    h.append("</table>")
    h.append(f'<p style="color:#555555; font-size:9pt;">{escape(DISCLAIMER)}</p>')
    return "<html><body style=\"font-family:Arial;\">" + "".join(h) + "</body></html>"


def history_html(bets, stats):
    sub = f'Bet history  |  generated {datetime.now().strftime("%d %b %Y %H:%M")}'
    h = [_head("Prediction & Bet History", sub)]
    h.append(
        f'<p><b>Bets:</b> {stats["total"]} &nbsp; <b>Won:</b> {stats["won"]} &nbsp; '
        f'<b>Lost:</b> {stats["lost"]} &nbsp; <b>Pending:</b> {stats["pending"]} &nbsp; '
        f'<b>Hit rate:</b> {stats["hit_rate"]:.1f}% &nbsp; <b>Staked:</b> {stats["staked"]:.2f} &nbsp; '
        f'<b>Profit:</b> {stats["profit"]:+.2f} &nbsp; <b>ROI:</b> {stats["roi"]:+.1f}%</p>')
    h.append('<table border="1" cellspacing="0" cellpadding="4" width="100%">')
    h.append("<tr>" + "".join(_th(x) for x in
             ("Date", "Match", "Pick", "Model %", "Odds", "Stake", "Status", "Result", "Profit")) + "</tr>")
    for b in bets:
        h.append("<tr>" + _td(b["match_date"] or "") + _td(f'{b["home"]} v {b["away"]}')
                 + _td(b["label"] or b["selection"])
                 + _td(f'{(b["model_prob"] or 0)*100:.0f}%', "right")
                 + _td(f'{b["odds"]:.2f}' if b["odds"] else "", "right")
                 + _td(f'{b["stake"]:.2f}' if b["stake"] else "", "right")
                 + _td(b["status"]) + _td(b["result"] or "")
                 + _td(f'{b["profit"]:+.2f}' if b["status"] in ("Won", "Lost") else "", "right")
                 + "</tr>")
    h.append("</table>")
    return "<html><body style=\"font-family:Arial;\">" + "".join(h) + "</body></html>"
