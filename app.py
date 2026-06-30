#!/usr/bin/env python3
"""
Congressional Rep Lookup — Lead Generation Tool
=================================================
Enter a ZIP code → see your reps
Want to know what they're investing in? → Enter your email
"""

import csv
import io
import json
import os
import urllib.request
from datetime import datetime
from flask import Flask, render_template_string, request, jsonify

app = Flask(__name__)

# ── Data sources ──────────────────────────────────────────────────

ZIP_CSV_URL = "https://raw.githubusercontent.com/OpenSourceActivismTech/us-zipcodes-congress/master/zccd.csv"
CIVIQ_API = "https://civdotiq.org/api/v1"
FILERS_URL = "https://raw.githubusercontent.com/kadoa-org/congress-trading-monitor/main/public/data/filers.json"
FILER_BASE_URL = "https://raw.githubusercontent.com/kadoa-org/congress-trading-monitor/main/public/data/filer/"

CACHE_DIR = os.path.expanduser("~/.hermes/cache/rep_lookup")
os.makedirs(CACHE_DIR, exist_ok=True)

STATE_NAMES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas",
    "CA": "California", "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware",
    "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho",
    "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland",
    "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi",
    "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
    "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina",
    "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah",
    "VT": "Vermont", "VA": "Virginia", "WA": "Washington", "WV": "West Virginia",
    "WI": "Wisconsin", "WY": "Wyoming"
}


def fetch_cached(url, cache_name, max_hours=24):
    """Fetch with local caching."""
    path = os.path.join(CACHE_DIR, cache_name)
    if os.path.exists(path):
        import time
        if time.time() - os.path.getmtime(path) < max_hours * 3600:
            with open(path) as f:
                return f.read()

    req = urllib.request.Request(url, headers={"User-Agent": "RepLookup/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = resp.read().decode()

    with open(path, "w") as f:
        f.write(data)
    return data


def load_zip_to_district():
    """Load zip code → (state, district) mapping."""
    raw = fetch_cached(ZIP_CSV_URL, "zccd.csv", max_hours=72)
    reader = csv.DictReader(io.StringIO(raw))
    mapping = {}
    for row in reader:
        z = row["zcta"]
        s = row["state_abbr"]
        d = row["cd"]
        if z not in mapping:
            mapping[z] = []
        mapping[z].append((s, d))
    return mapping


def get_reps_by_district(state, district):
    """Get reps for a state+district via CIV.IQ."""
    reps = {"house": [], "senate": []}
    try:
        raw = fetch_cached(f"{CIVIQ_API}/representatives?state={state}&chamber=house", f"house_{state}.json", 6)
        for r in json.loads(raw).get("data", []):
            if str(r.get("district", "")) == str(district):
                reps["house"].append(r)
    except:
        pass
    try:
        raw = fetch_cached(f"{CIVIQ_API}/representatives?state={state}&chamber=senate", f"sen_{state}.json", 6)
        reps["senate"] = json.loads(raw).get("data", [])
    except:
        pass
    return reps


def load_filers():
    """Load the kadoa filers list (name → filer_id)."""
    raw = fetch_cached(FILERS_URL, "filers.json", 24)
    return json.loads(raw)


def find_filer_id(name, filers):
    """Match a rep name to their kadoa filer ID."""
    name_lower = name.lower().strip()
    for f in filers:
        if f.get("full_name", "").lower() == name_lower:
            return f["id"]
    # Partial match: firstname + lastname
    parts = name_lower.split()
    if len(parts) >= 2:
        first, last = parts[0], parts[-1]
        for f in filers:
            fn = f.get("full_name", "").lower()
            if first in fn and last in fn:
                return f["id"]
    return None


def get_trades(filer_id, limit=10):
    """Get stock trades for a filer."""
    url = FILER_BASE_URL + filer_id + ".json"
    try:
        raw = fetch_cached(url, f"filer_{filer_id}.json", 24)
        data = json.loads(raw)
        trades = data.get("trades", [])
        trades.sort(key=lambda t: t.get("transaction_date", ""), reverse=True)
        return trades[:limit]
    except:
        return []


def save_lead(name, email, zip_code, rep_name):
    """Save a lead to file."""
    leads_file = os.path.join(CACHE_DIR, "leads.txt")
    with open(leads_file, "a") as f:
        f.write(f"{name} | {email} | ZIP:{zip_code} | Rep:{rep_name} | {datetime.now().isoformat()}\n")
    print(f"\n📬 NEW LEAD: {name} | {email} | ZIP:{zip_code} | Rep:{rep_name}")


# ── HTML Template ────────────────────────────────────────────────

PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Find Your Representative</title>
<style>
  * { margin:0; padding:0; box-sizing:border-box; }
  body { font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif; background:#f0f2f5; color:#1a1a2e; }
  .header { background:linear-gradient(135deg,#1a1a2e,#16213e); color:white; padding:40px 20px; text-align:center; }
  .header h1 { font-size:28px; margin-bottom:8px; }
  .header p { opacity:.8; font-size:15px; }
  .container { max-width:720px; margin:0 auto; padding:20px; }
  .search-box { background:white; border-radius:12px; padding:30px; text-align:center; box-shadow:0 2px 8px rgba(0,0,0,.08); margin-top:-20px; position:relative; }
  .search-box h2 { font-size:18px; margin-bottom:16px; color:#333; }
  .zip-row { display:flex; gap:10px; max-width:400px; margin:0 auto; }
  .zip-row input { flex:1; padding:12px 16px; border:2px solid #e0e0e0; border-radius:8px; font-size:16px; outline:none; }
  .zip-row input:focus { border-color:#1a1a2e; }
  .zip-row button { padding:12px 24px; background:#1a1a2e; color:white; border:none; border-radius:8px; font-size:16px; cursor:pointer; }
  .zip-row button:hover { background:#16213e; }
  .demo { font-size:13px; color:#888; margin-top:8px; }
  .demo span { cursor:pointer; color:#1a5bcc; text-decoration:underline; }
  .error { background:#fff0f0; border:1px solid #fcc; color:#c00; padding:12px; border-radius:8px; margin-top:16px; display:none; }
  .loading { margin-top:16px; color:#666; display:none; }

  .results { margin-top:24px; }
  .section-title { font-size:14px; text-transform:uppercase; letter-spacing:1px; color:#666; margin-bottom:12px; margin-top:24px; }

  .rep-card { background:white; border-radius:12px; padding:20px; margin-bottom:16px; box-shadow:0 2px 8px rgba(0,0,0,.08); display:flex; gap:16px; align-items:flex-start; }
  .rep-photo { width:72px; height:72px; border-radius:50%; background:#e0e0e0; flex-shrink:0; overflow:hidden; }
  .rep-photo img { width:100%; height:100%; object-fit:cover; }
  .rep-info { flex:1; min-width:0; }
  .rep-name { font-size:18px; font-weight:600; }
  .rep-party { display:inline-block; font-size:12px; padding:2px 8px; border-radius:4px; margin-left:8px; vertical-align:middle; }
  .party-D { background:#e3f0ff; color:#1a5bcc; }
  .party-R { background:#ffe8e8; color:#cc1a1a; }
  .party-I { background:#f0e8e0; color:#8a6a3a; }
  .rep-detail { font-size:14px; color:#666; margin-top:4px; }
  .rep-links { margin-top:10px; display:flex; gap:10px; flex-wrap:wrap; }
  .rep-links a { font-size:13px; color:#1a5bcc; text-decoration:none; padding:4px 12px; border:1px solid #1a5bcc; border-radius:4px; }
  .rep-links a:hover { background:#1a5bcc; color:white; }

  /* Email gate for trades */
  .invest-gate { margin-top:12px; padding:12px; background:#fff8e6; border:1px solid #f5c542; border-radius:8px; text-align:center; }
  .invest-gate p { font-size:13px; color:#8a6a1a; margin-bottom:8px; }
  .invest-gate .gate-form { display:flex; gap:8px; max-width:350px; margin:0 auto; }
  .invest-gate input { flex:1; padding:8px 12px; border:1px solid #ddd; border-radius:6px; font-size:13px; outline:none; }
  .invest-gate button { padding:8px 16px; background:#f5a623; color:#1a1a2e; border:none; border-radius:6px; font-size:13px; font-weight:600; cursor:pointer; }
  .invest-gate button:hover { background:#e69500; }
  .invest-gate .small { font-size:11px; color:#999; margin-top:6px; }

  .trades-box { margin-top:12px; display:none; }
  .trades-box.show { display:block; }
  .trades-box table { width:100%; border-collapse:collapse; font-size:13px; }
  .trades-box th { background:#f5f5f5; padding:8px 10px; text-align:left; font-weight:600; color:#333; border-bottom:2px solid #ddd; }
  .trades-box td { padding:8px 10px; border-bottom:1px solid #eee; }
  .trades-type-buy { color:#1a7a1a; font-weight:600; }
  .trades-type-sell { color:#cc1a1a; font-weight:600; }
  .trades-none { font-size:13px; color:#888; padding:12px; text-align:center; }

  .footer { text-align:center; padding:20px; font-size:13px; color:#999; }

  @media (max-width:600px) {
    .zip-row { flex-direction:column; }
    .rep-card { flex-direction:column; align-items:center; text-align:center; }
    .rep-links { justify-content:center; }
    .invest-gate .gate-form { flex-direction:column; }
  }
</style>
</head>
<body>

<div class="header">
  <h1>🏛️ Find Your Representative</h1>
  <p>See voting records and stock trades for your members of Congress</p>
</div>

<div class="container">
  <div class="search-box">
    <h2>Enter your ZIP code</h2>
    <div class="zip-row">
      <input type="text" id="zipInput" placeholder="e.g. 33602" maxlength="5" onkeypress="if(event.key==='Enter') lookup()">
      <button onclick="lookup()">Search</button>
    </div>
    <div class="demo">
      Try: <span onclick="setZip('33602')">33602 (Tampa)</span> ·
      <span onclick="setZip('10001')">10001 (NYC)</span> ·
      <span onclick="setZip('90210')">90210 (LA)</span>
    </div>
    <div id="status" class="loading">Loading...</div>
    <div id="error" class="error"></div>
  </div>

  <div id="results" class="results"></div>
</div>

<div class="footer">Data from public government filings</div>

<script>
function setZip(z) { document.getElementById('zipInput').value = z; lookup(); }

function lookup() {
  const zip = document.getElementById('zipInput').value.trim();
  if (!zip || zip.length !== 5) { showError('Enter a 5-digit ZIP code.'); return; }

  document.getElementById('status').style.display = 'block';
  document.getElementById('error').style.display = 'none';
  document.getElementById('results').innerHTML = '';

  fetch('/lookup/' + zip)
    .then(r => r.json())
    .then(data => {
      document.getElementById('status').style.display = 'none';
      if (data.error) { showError(data.error); return; }
      renderResults(data);
    })
    .catch(() => {
      document.getElementById('status').style.display = 'none';
      showError('Could not load data. Try again.');
    });
}

function showError(msg) {
  const el = document.getElementById('error');
  el.textContent = msg;
  el.style.display = 'block';
}

function renderResults(data) {
  let html = '';

  if (data.location && data.location.city) {
    html += `<div style="background:#e8f0fe;border-radius:8px;padding:10px 16px;margin-bottom:16px;font-size:14px;color:#1a5bcc;">
      📍 ${data.location.city}, ${data.location.state} · District ${data.district === '0' ? 'At-Large' : data.district}
    </div>`;
  }

  // House rep
  const rep = data.rep; // single house rep for their district
  if (rep) {
    const pc = rep.party === 'Republican' ? 'R' : rep.party === 'Democrat' ? 'D' : 'I';
    const pcClass = 'party-' + pc;
    const photo = `https://unitedstates.github.io/images/congress/225x275/${rep.bioguideId}.jpg`;
    const watchUrl = `https://capitolwatch.us?q=${encodeURIComponent(rep.name)}`;
    const ds = rep.district && rep.district !== '0' ? rep.district : 'AL';

    html += `<div class="section-title">🏛️ Your Representative</div>`;
    html += `<div class="rep-card">`;
    html += `<div class="rep-photo"><img src="${photo}" alt="${rep.name}" onerror="this.src='data:image/svg+xml,<svg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 100 100%22><rect fill=%22%23ddd%22 width=%22100%22 height=%22100%22/><text fill=%22%23999%22 font-size=%2236%22 x=%2225%22 y=%2265%22>?</text></svg>'"></div>`;
    html += `<div class="rep-info">`;
    html += `<div class="rep-name">${rep.name} <span class="rep-party ${pcClass}">${pc}</span></div>`;
    html += `<div class="rep-detail">${rep.title || 'Representative'} · ${rep.state}-${ds}${rep.yearsInOffice ? ' · ' + rep.yearsInOffice + ' yrs' : ''}</div>`;
    html += `<div class="rep-links"><a href="${watchUrl}" target="_blank">📋 Voting Record</a>${rep.website ? `<a href="${rep.website}" target="_blank">🌐 Website</a>` : ''}</div>`;
    html += `</div></div>`;

    // INVESTING GATE
    html += `<div class="invest-gate" id="gate-${rep.bioguideId}">`;
    html += `<p>🔒 <strong>What is ${rep.name.split(' ').pop()} investing in?</strong> Enter your email to see their stock trades.</p>`;
    html += `<div class="gate-form">`;
    html += `<input type="text" id="name-${rep.bioguideId}" placeholder="Your name">`;
    html += `<input type="email" id="email-${rep.bioguideId}" placeholder="Your email">`;
    html += `<button onclick="unlockTrades('${rep.bioguideId}','${rep.name.replace(/'/g,"\\'")}')">Unlock →</button>`;
    html += `</div>`;
    html += `<div class="small">Used for email gating only. No spam.</div>`;
    html += `</div>`;
    html += `<div class="trades-box" id="trades-${rep.bioguideId}"></div>`;
  }

  // Senators
  if (data.senate && data.senate.length) {
    html += `<div class="section-title" style="margin-top:24px">🇺🇸 Your Senators</div>`;
    data.senate.forEach(s => {
      const pc = s.party === 'Republican' ? 'R' : s.party === 'Democrat' ? 'D' : 'I';
      const pcClass = 'party-' + pc;
      const photo = `https://unitedstates.github.io/images/congress/225x275/${s.bioguideId}.jpg`;
      const watchUrl = `https://capitolwatch.us?q=${encodeURIComponent(s.name)}`;

      html += `<div class="rep-card">`;
      html += `<div class="rep-photo"><img src="${photo}" onerror="this.src='data:image/svg+xml,<svg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 100 100%22><rect fill=%22%23ddd%22 width=%22100%22 height=%22100%22/><text fill=%22%23999%22 font-size=%2236%22 x=%2225%22 y=%2265%22>?</text></svg>'"></div>`;
      html += `<div class="rep-info">`;
      html += `<div class="rep-name">${s.name} <span class="rep-party ${pcClass}">${pc}</span></div>`;
      html += `<div class="rep-detail">${s.title || 'Senator'} · ${s.state}${s.yearsInOffice ? ' · ' + s.yearsInOffice + ' yrs' : ''}</div>`;
      html += `<div class="rep-links"><a href="${watchUrl}" target="_blank">📋 Voting Record</a>${s.website ? `<a href="${s.website}" target="_blank">🌐 Website</a>` : ''}</div>`;
      html += `</div></div>`;
    });
  }

  document.getElementById('results').innerHTML = html;
}

function unlockTrades(bioguideId, repName) {
  const nameEl = document.getElementById('name-' + bioguideId);
  const emailEl = document.getElementById('email-' + bioguideId);
  const gateEl = document.getElementById('gate-' + bioguideId);
  const tradesEl = document.getElementById('trades-' + bioguideId);

  const name = nameEl ? nameEl.value.trim() : '';
  const email = emailEl ? emailEl.value.trim() : '';
  const zip = document.getElementById('zipInput').value.trim();

  if (!email) { alert('Please enter your email.'); return; }
  if (!name) { alert('Please enter your name.'); return; }

  tradesEl.innerHTML = '<div class="loading" style="display:block">Loading trades...</div>';

  fetch('/trades', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name, email, zip, rep_name: repName })
  })
  .then(r => r.json())
  .then(data => {
    if (data.error) {
      tradesEl.innerHTML = '<div class="trades-none">No trade data available for this representative.</div>';
      return;
    }
    gateEl.style.display = 'none';
    tradesEl.classList.add('show');
    renderTrades(tradesEl, data.trades, repName);
  })
  .catch(() => {
    tradesEl.innerHTML = '<div class="trades-none">Error loading trades.</div>';
  });
}

function renderTrades(el, trades, repName) {
  if (!trades || trades.length === 0) {
    el.innerHTML = '<div class="trades-none">No disclosed stock trades found for ' + repName + '.</div>';
    return;
  }

  let total = trades.length;
  let html = `<div style="margin-bottom:8px;font-size:13px;color:#666;">📊 <strong>${repName}</strong> — ${total} recent disclosed trade${total>1?'s':''}</div>`;
  html += '<table><tr><th>Ticker</th><th>Asset</th><th>Type</th><th>Amount</th><th>Date</th></tr>';

  trades.forEach(t => {
    const ticker = t.ticker || 'N/A';
    const asset = (t.asset_name || 'Unknown').substring(0, 30);
    let txType = (t.transaction_type || '?').toUpperCase();
    let typeClass = '';
    if (txType.includes('PURCHASE')) { txType = 'BUY'; typeClass = 'trades-type-buy'; }
    else if (txType.includes('SALE') || txType.includes('SELL')) { txType = 'SELL'; typeClass = 'trades-type-sell'; }
    else { txType = txType.substring(0, 4); }

    const amount = t.amount_range_label || '?';
    const date = (t.transaction_date || '').substring(0, 10);

    html += `<tr><td><strong>${ticker}</strong></td><td>${asset}</td><td class="${typeClass}">${txType}</td><td>${amount}</td><td>${date}</td></tr>`;
  });

  html += '</table>';
  el.innerHTML = html;
}
</script>
</body>
</html>"""


# ── Routes ────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template_string(PAGE)


@app.route("/lookup/<zip_code>")
def lookup(zip_code):
    zip_code = zip_code.strip()[:5]
    if not zip_code.isdigit() or len(zip_code) != 5:
        return jsonify({"error": "Invalid ZIP code."})

    try:
        zip_map = load_zip_to_district()
    except Exception as e:
        return jsonify({"error": f"Could not load data: {e}"})

    if zip_code not in zip_map:
        # Try without leading zeros
        zip_int = int(zip_code)
        for z, v in zip_map.items():
            if int(z) == zip_int:
                zip_code = z
                break
        else:
            return jsonify({"error": f"No reps found for ZIP {zip_code}. Try a nearby ZIP."})

    districts = zip_map[zip_code]
    state = districts[0][0]
    district = districts[0][1]

    # Get location
    location = {"city": "", "state": state}
    try:
        req = urllib.request.Request(f"https://ziptasticapi.com/{zip_code}", headers={"User-Agent": "RepLookup/1.0"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            d = json.loads(resp.read().decode())
            location["city"] = d.get("city", "")
    except:
        pass

    reps = get_reps_by_district(state, district)
    rep = reps["house"][0] if reps["house"] else None

    return jsonify({
        "zip": zip_code,
        "district": district,
        "state_name": STATE_NAMES.get(state, state),
        "location": location,
        "rep": rep,
        "senate": reps.get("senate", [])
    })


@app.route("/trades", methods=["POST"])
def trades():
    data = request.get_json()
    name = data.get("name", "")
    email = data.get("email", "")
    zip_code = data.get("zip", "")
    rep_name = data.get("rep_name", "")

    if not email:
        return jsonify({"error": "Email required"})

    # Save lead
    save_lead(name, email, zip_code, rep_name)

    # Load filers and find matching rep
    try:
        filers = load_filers()
    except:
        return jsonify({"error": "Could not load filers data"})

    filer_id = find_filer_id(rep_name, filers)
    if not filer_id:
        return jsonify({"error": "No trade data for this rep"})

    trades_data = get_trades(filer_id, limit=15)
    return jsonify({"trades": trades_data, "filer_id": filer_id})


if __name__ == "__main__":
    print("\n" + "=" * 55)
    print("  🏛️  Congressional Rep Lookup — Lead Generator")
    print("  Open: http://127.0.0.1:5001")
    print("=" * 55 + "\n")
    app.run(host="127.0.0.1", port=5001, debug=True)
