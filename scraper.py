from curl_cffi import requests
from bs4 import BeautifulSoup
import json
import time
import re
import sys

BASE_URL = "https://www.footywire.com/afl/footy/"
PLAYER_URL = BASE_URL + "pg-adelaide-crows--rory-laird"
PLAYER_NAME = "Rory Laird"
TEAM_NAME = "Adelaide Crows"
YEAR = 2026
DELAY = 0.6

# FootyWire lists opponents by nickname — normalise to full club names
NICKNAME_TO_TEAM = {
    "crows": "Adelaide",
    "lions": "Brisbane",
    "blues": "Carlton",
    "magpies": "Collingwood",
    "bombers": "Essendon",
    "dockers": "Fremantle",
    "cats": "Geelong",
    "suns": "Gold Coast",
    "giants": "Greater Western Sydney",
    "hawks": "Hawthorn",
    "demons": "Melbourne",
    "kangaroos": "North Melbourne",
    "power": "Port Adelaide",
    "tigers": "Richmond",
    "saints": "St Kilda",
    "swans": "Sydney",
    "eagles": "West Coast",
    "bulldogs": "Western Bulldogs",
}


def normalise_opponent(name):
    """Convert a team nickname (e.g. 'Magpies') to its full club name (e.g. 'Collingwood')."""
    return NICKNAME_TO_TEAM.get(name.strip().lower(), name.strip())


session = requests.Session()


def fetch(url):
    time.sleep(DELAY)
    resp = session.get(url, impersonate="chrome", timeout=30)
    if resp.status_code == 503:
        print("\n  ERROR: FootyWire returned 503 (Cloudflare bot protection).")
        print("  You need a browser cookie to bypass this.\n")
        print("  Steps:")
        print("    1. Open https://www.footywire.com/afl/footy/ft_teams in Chrome")
        print("    2. Press F12 > Application > Cookies > copy JSESSIONID value")
        print("    3. Run: python scraper.py --cookie YOUR_JSESSIONID_VALUE\n")
        sys.exit(1)
    resp.raise_for_status()
    return BeautifulSoup(resp.text, "html.parser")


def get_game_log():
    print(f"Fetching game log for {PLAYER_NAME}...")
    soup = fetch(PLAYER_URL)

    games = []
    tables = soup.find_all("table")

    game_table = None
    for table in tables:
        headers = [th.get_text(strip=True) for th in table.find_all("th")]
        if "K" in headers and "HB" in headers and "D" in headers:
            rows = table.find_all("tr")
            data_rows = [r for r in rows[1:] if len(r.find_all("td")) >= 8]
            if data_rows:
                first_cells = [c.get_text(strip=True) for c in data_rows[0].find_all("td")]
                if first_cells[0] and ("round" in first_cells[0].lower() or "final" in first_cells[0].lower()):
                    game_table = table
                    break

    if not game_table:
        print("  No game table found")
        return []

    rows = game_table.find_all("tr")[1:]
    stat_keys = ["k", "hb", "d", "m", "g", "b", "t", "ho", "ga", "i50", "cl", "cg", "r50", "ff", "fa", "af", "sc"]

    for row in rows:
        cells = row.find_all("td")
        if len(cells) < 8:
            continue

        raw = [c.get_text(strip=True) for c in cells]

        if not raw[0] or raw[0].lower() in ("totals", "averages", "total", "average"):
            continue

        round_text = raw[0].strip()
        valid_prefixes = ("round", "r1", "r2", "qf", "ef", "sf", "pf", "gf", "grand", "qualifying", "semi", "preliminary")
        if not any(round_text.lower().startswith(p) for p in valid_prefixes):
            continue

        game = {
            "round": round_text,
            "date": raw[1] if len(raw) > 1 else "",
            "opp": normalise_opponent(raw[2]) if len(raw) > 2 else "",
            "result": raw[3].strip() if len(raw) > 3 else "",
        }

        for i, key in enumerate(stat_keys):
            idx = 4 + i
            if idx < len(raw):
                try:
                    val = raw[idx].replace(",", "")
                    game[key] = int(val) if val else 0
                except ValueError:
                    try:
                        game[key] = float(val)
                    except ValueError:
                        game[key] = 0
            else:
                game[key] = 0

        games.append(game)

    print(f"  Found {len(games)} games")
    return games


def format_for_export(game):
    r = game["round"]
    match = re.match(r"Round\s+(\d+)", r, re.IGNORECASE)
    round_val = int(match.group(1)) if match else r

    date_raw = game.get("date", "")
    date_val = date_raw
    try:
        months = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
                  "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12}
        parts = date_raw.split()
        if len(parts) == 2:
            mon = months.get(parts[0].lower()[:3])
            day = int(parts[1])
            if mon:
                date_val = f"{YEAR}-{mon:02d}-{day:02d}"
    except Exception:
        pass

    result_raw = game.get("result", "")
    result_val = result_raw
    if result_raw.lower().startswith("win"):
        result_val = "W" + result_raw[3:]
    elif result_raw.lower().startswith("loss"):
        result_val = "L" + result_raw[4:]
    elif result_raw.lower().startswith("draw"):
        result_val = "D" + result_raw[4:]

    return {
        "round": round_val,
        "date": date_val,
        "opp": game.get("opp", ""),
        "result": result_val,
        "disp": game.get("d", 0),
        "k": game.get("k", 0),
        "hb": game.get("hb", 0),
        "m": game.get("m", 0),
        "g": game.get("g", 0),
        "b": game.get("b", 0),
        "ho": game.get("ho", 0),
        "t": game.get("t", 0),
    }


def build_html(games):
    data_json = json.dumps(games, indent=2, ensure_ascii=False)

    html = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>AFL 2026 — Rory Laird Stats | Adelaide Crows</title>
<style>
*, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }

:root {
  --bg: #f5f6fa;
  --surface: #ffffff;
  --surface2: #f0f1f5;
  --text: #1a1a2e;
  --text-dim: #6b7280;
  --border: #e2e5ed;
  --accent: #002b5c;
  --accent2: #ffffff;
  --row-alt: rgba(0,0,0,0.02);
  --row-hover: rgba(0,0,0,0.04);
}

body {
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
  background: var(--bg);
  color: var(--text);
  min-height: 100vh;
}

.header {
  background: var(--surface);
  border-bottom: 3px solid var(--accent);
  padding: 16px 24px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
  box-shadow: 0 1px 3px rgba(0,0,0,0.08);
}

.header-left {
  display: flex;
  align-items: center;
  gap: 16px;
}

.header h1 {
  font-size: 22px;
  font-weight: 700;
  letter-spacing: -0.5px;
}

.header h1 span {
  color: var(--accent);
}

.btn {
  background: var(--surface2);
  color: var(--text);
  border: 1px solid var(--border);
  padding: 8px 16px;
  border-radius: 6px;
  font-size: 13px;
  cursor: pointer;
  transition: all 0.15s;
}
.btn:hover { background: var(--border); }

.player-name-bar {
  padding: 20px 24px 16px;
  font-size: 15px;
  color: var(--text-dim);
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
}
.player-name-bar strong { color: var(--text); font-size: 18px; }

.btn-download {
  background: var(--accent);
  color: var(--accent2);
  border: none;
  font-weight: 600;
}
.btn-download:hover { filter: brightness(1.15); background: var(--accent); }

.cards {
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 12px;
  padding: 0 24px 20px;
}

.card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 16px;
  border-top: 3px solid var(--accent);
  box-shadow: 0 1px 3px rgba(0,0,0,0.06);
}

.card-value {
  font-size: 28px;
  font-weight: 700;
  margin-bottom: 4px;
}

.card-label {
  font-size: 11px;
  text-transform: uppercase;
  letter-spacing: 1px;
  color: var(--text-dim);
}

.table-wrap {
  padding: 0 24px 40px;
  overflow-x: auto;
}

table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
  min-width: 800px;
}

thead th {
  background: var(--accent);
  color: var(--accent2);
  padding: 10px 8px;
  text-align: center;
  font-weight: 600;
  font-size: 12px;
  position: sticky;
  top: 0;
  white-space: nowrap;
  cursor: pointer;
  user-select: none;
}
thead th:first-child { text-align: left; border-radius: 6px 0 0 0; }
thead th:last-child { border-radius: 0 6px 0 0; }
thead th:hover { filter: brightness(1.15); }
thead th.sort-asc::after { content: " \\25B2"; font-size: 10px; }
thead th.sort-desc::after { content: " \\25BC"; font-size: 10px; }

tbody tr { border-bottom: 1px solid var(--border); }
tbody tr:nth-child(even) { background: var(--row-alt); }
tbody tr:hover { background: var(--row-hover); }

td {
  padding: 9px 8px;
  text-align: center;
  white-space: nowrap;
}
td:first-child { text-align: left; font-weight: 600; }

.result-win { color: #2e7d32; }
.result-loss { color: #c62828; }
.result-draw { color: #e65100; }

.dl-btn {
  background: none;
  border: 1px solid var(--border);
  color: var(--text-dim);
  padding: 4px 8px;
  border-radius: 4px;
  font-size: 11px;
  cursor: pointer;
  white-space: nowrap;
  transition: all 0.15s;
}
.dl-btn:hover { border-color: var(--accent); color: var(--accent); }

.source {
  text-align: center;
  padding: 0 24px 24px;
  font-size: 12px;
  color: var(--text-dim);
}
.source a { color: var(--accent); }

@media (max-width: 900px) {
  .cards { grid-template-columns: repeat(3, 1fr); }
}
@media (max-width: 640px) {
  .cards { grid-template-columns: repeat(2, 1fr); }
  .header { flex-direction: column; align-items: flex-start; }
  .player-name-bar { flex-direction: column; align-items: flex-start; }
  .btn-download { width: 100%; text-align: center; }
}
</style>
</head>
<body>

<div class="header">
  <div class="header-left">
    <h1>AFL <span>2026</span> Stats</h1>
  </div>
</div>

<div class="player-name-bar">
  <span><strong>Laird, Rory</strong> — Adelaide Crows</span>
  <button class="btn btn-download" onclick="downloadAllGames()">Download All Games JSON</button>
</div>

<div class="cards">
  <div class="card"><div class="card-value" id="cGames">—</div><div class="card-label">Games</div></div>
  <div class="card"><div class="card-value" id="cDisp">—</div><div class="card-label">Avg Disposals</div></div>
  <div class="card"><div class="card-value" id="cGoals">—</div><div class="card-label">Total Goals</div></div>
  <div class="card"><div class="card-value" id="cMarks">—</div><div class="card-label">Avg Marks</div></div>
  <div class="card"><div class="card-value" id="cTackles">—</div><div class="card-label">Avg Tackles</div></div>
</div>

<div class="table-wrap">
  <table id="statsTable">
    <thead>
      <tr>
        <th data-key="round">Round</th>
        <th data-key="date">Date</th>
        <th data-key="opp">Opp</th>
        <th data-key="result">Result</th>
        <th data-key="k">K</th>
        <th data-key="hb">HB</th>
        <th data-key="d">D</th>
        <th data-key="m">M</th>
        <th data-key="g">G</th>
        <th data-key="b">B</th>
        <th data-key="t">T</th>
        <th data-key="ho">HO</th>
        <th data-key="ga">GA</th>
        <th data-key="i50">I50</th>
        <th data-key="cl">CL</th>
        <th data-key="cg">CG</th>
        <th data-key="r50">R50</th>
        <th data-key="ff">FF</th>
        <th data-key="fa">FA</th>
        <th data-key="af">AF</th>
        <th data-key="sc">SC</th>
        <th></th>
      </tr>
    </thead>
    <tbody id="statsBody"></tbody>
  </table>
</div>

<div class="source">
  Data sourced from <a href="https://www.footywire.com" target="_blank">FootyWire</a>
</div>

<script>
var GAMES = """ + data_json + """;

var currentSort = { key: null, asc: true };

function escHtml(s) {
  var d = document.createElement("div");
  d.appendChild(document.createTextNode(s));
  return d.innerHTML;
}

function updateCards(games) {
  var n = games.length;
  document.getElementById("cGames").textContent = n;
  if (n === 0) return;
  var totD = 0, totG = 0, totM = 0, totT = 0;
  for (var i = 0; i < n; i++) {
    totD += games[i].d || 0;
    totG += games[i].g || 0;
    totM += games[i].m || 0;
    totT += games[i].t || 0;
  }
  document.getElementById("cDisp").textContent = (totD / n).toFixed(1);
  document.getElementById("cGoals").textContent = totG;
  document.getElementById("cMarks").textContent = (totM / n).toFixed(1);
  document.getElementById("cTackles").textContent = (totT / n).toFixed(1);
}

function renderTable(games) {
  var cols = ["round","date","opp","result","k","hb","d","m","g","b","t","ho","ga","i50","cl","cg","r50","ff","fa","af","sc"];
  var html = "";
  for (var i = 0; i < games.length; i++) {
    var g = games[i];
    html += "<tr>";
    for (var c = 0; c < cols.length; c++) {
      var val = g[cols[c]];
      if (val === undefined || val === null) val = "";
      var cls = "";
      if (cols[c] === "result") {
        var r = String(val).toLowerCase();
        if (r.indexOf("win") === 0) cls = ' class="result-win"';
        else if (r.indexOf("loss") === 0 || r.indexOf("lost") === 0) cls = ' class="result-loss"';
        else if (r.indexOf("draw") === 0) cls = ' class="result-draw"';
      }
      html += "<td" + cls + ">" + escHtml(String(val)) + "</td>";
    }
    html += '<td><button class="dl-btn" onclick="downloadSingleGame(' + i + ')">JSON</button></td>';
    html += "</tr>";
  }
  document.getElementById("statsBody").innerHTML = html;
}

document.querySelector("thead").addEventListener("click", function(e) {
  var th = e.target.closest("th");
  if (!th || !th.dataset.key) return;
  var key = th.dataset.key;
  var asc = (currentSort.key === key) ? !currentSort.asc : true;
  currentSort = { key: key, asc: asc };

  var numKeys = ["k","hb","d","m","g","b","t","ho","ga","i50","cl","cg","r50","ff","fa","af","sc"];
  var isNum = numKeys.indexOf(key) !== -1;

  GAMES.sort(function(a, b) {
    var va = a[key], vb = b[key];
    if (isNum) {
      va = parseFloat(va) || 0;
      vb = parseFloat(vb) || 0;
      return asc ? va - vb : vb - va;
    }
    va = String(va || "");
    vb = String(vb || "");
    return asc ? va.localeCompare(vb) : vb.localeCompare(va);
  });

  var ths = document.querySelectorAll("thead th");
  for (var i = 0; i < ths.length; i++) {
    ths[i].classList.remove("sort-asc", "sort-desc");
  }
  th.classList.add(asc ? "sort-asc" : "sort-desc");

  renderTable(GAMES);
});

function formatGameForExport(g) {
  var roundNum = g.round;
  var m = String(roundNum).match(/\\d+/);
  if (m) roundNum = parseInt(m[0]);

  var result = String(g.result || "");
  if (result.toLowerCase().indexOf("win") === 0) result = "W" + result.substring(3);
  else if (result.toLowerCase().indexOf("loss") === 0) result = "L" + result.substring(4);
  else if (result.toLowerCase().indexOf("draw") === 0) result = "D" + result.substring(4);

  var dateStr = g.date || "";
  var months = {jan:"01",feb:"02",mar:"03",apr:"04",may:"05",jun:"06",jul:"07",aug:"08",sep:"09",oct:"10",nov:"11",dec:"12"};
  var dp = dateStr.trim().split(/\\s+/);
  if (dp.length === 2) {
    var mon = months[dp[0].toLowerCase().substring(0,3)] || "01";
    var day = dp[1].length === 1 ? "0" + dp[1] : dp[1];
    dateStr = "2026-" + mon + "-" + day;
  }

  return {
    round: roundNum,
    date: dateStr,
    opp: g.opp || "",
    result: result,
    disp: g.d || 0,
    k: g.k || 0,
    hb: g.hb || 0,
    m: g.m || 0,
    g: g.g || 0,
    b: g.b || 0,
    ho: g.ho || 0,
    t: g.t || 0
  };
}

function downloadJSON(obj, filename) {
  var str = JSON.stringify(obj, null, 2);
  var blob = new Blob([str], { type: "application/json" });
  var url = URL.createObjectURL(blob);
  var a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

function downloadSingleGame(idx) {
  var g = GAMES[idx];
  if (!g) return;
  var exported = formatGameForExport(g);
  var roundLabel = String(g.round).replace(/\\s+/g, "_");
  downloadJSON(exported, "rory_laird_" + roundLabel + ".json");
}

function downloadAllGames() {
  if (!GAMES || GAMES.length === 0) return;
  var exported = GAMES.map(formatGameForExport);
  downloadJSON(exported, "rory_laird_2026_all_games.json");
}

updateCards(GAMES);
renderTable(GAMES);
</script>

</body>
</html>"""
    return html


def main():
    print(f"=== AFL {YEAR} — Rory Laird Stats Scraper ===\n")

    # Parse --cookie arg
    cookie = None
    args = sys.argv[1:]
    if len(args) >= 2 and args[0] == "--cookie":
        cookie = args[1]

    if cookie:
        session.cookies.set("JSESSIONID", cookie, domain="www.footywire.com", path="/afl/")
        print(f"Using provided JSESSIONID cookie\n")

    games = get_game_log()

    if not games:
        print("No games found. Exiting.")
        return

    # Sort by round number ascending
    def round_sort_key(g):
        m = re.match(r"Round\s+(\d+)", g["round"], re.IGNORECASE)
        return int(m.group(1)) if m else 999
    games.sort(key=round_sort_key)

    # Write JSON
    export_games = [format_for_export(g) for g in games]
    with open("rory_laird_2026.json", "w", encoding="utf-8") as f:
        json.dump(export_games, f, indent=2, ensure_ascii=False)
    print("[OK] rory_laird_2026.json")

    # Write self-contained HTML
    html = build_html(games)
    with open("player_stats.html", "w", encoding="utf-8") as f:
        f.write(html)
    print("[OK] player_stats.html (self-contained, works from file://)")

    print(f"\nDone! {len(games)} games scraped.")


if __name__ == "__main__":
    main()
