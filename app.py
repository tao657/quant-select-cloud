"""
QuantSelect - A股智能选股系统 (Flask整合版)
直接运行此文件即可启动服务
"""
import os
from flask import Flask, render_template_string, request, jsonify
import tushare as ts
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import json

app = Flask(__name__)

# Tushare Token配置
TUSHARE_TOKEN = os.getenv("TUSHARE_TOKEN", "538776a2b94373a37c5c1966a235440aa4a7338e62558a9e09913479")
ts.set_token(TUSHARE_TOKEN)
pro = ts.pro_api()

# 允许的股票代码前缀
ALLOWED_PREFIXES = ["00", "60"]
EXCLUDE_KEYWORDS = ["ST", "*ST", "S*ST", "SST"]

# ==================== 股票数据函数 ====================

def get_stock_list():
    """获取股票列表"""
    try:
        df = ts.get_today_all()
        if df is None or df.empty:
            return []
        
        # 过滤代码
        df = df[df['code'].str.startswith(tuple(ALLOWED_PREFIXES))]
        
        # 排除ST
        for kw in EXCLUDE_KEYWORDS:
            df = df[~df['name'].str.contains(kw, na=False)]
        
        # 转换格式
        stocks = []
        for _, row in df.iterrows():
            code = row['code']
            prefix = '6' if code.startswith('6') else '0'
            ts_code = f"{prefix}{code}.{'SH' if prefix == '6' else 'SZ'}"
            stocks.append({
                'ts_code': ts_code,
                'name': row['name'],
                'trade': row.get('trade', 0),
                'change_pct': row.get('change', 0),
                'open': row.get('open', 0),
                'high': row.get('high', 0),
                'low': row.get('low', 0),
                'vol': row.get('volume', 0),
                'amount': row.get('amount', 0),
                'turnover': row.get('turnover', 0),
                'circ_mv': row.get('circ_mv', 0),
                'pe': row.get('pe', 0),
                'pb': row.get('pb', 0)
            })
        return stocks
    except Exception as e:
        print(f"获取股票列表失败: {e}")
        return []

def get_kline_data(ts_code, start_date=None, end_date=None, freq='D'):
    """获取K线数据"""
    try:
        if not end_date:
            end_date = datetime.now().strftime('%Y%m%d')
        if not start_date:
            start_date = (datetime.now() - timedelta(days=365)).strftime('%Y%m%d')
        
        df = ts.pro_bar(
            ts_code=ts_code,
            start_date=start_date,
            end_date=end_date,
            freq=freq
        )
        
        if df is None or df.empty:
            return None
        
        df = df.sort_values('trade_date')
        
        # 计算均线
        df['ma5'] = df['close'].rolling(5).mean()
        df['ma10'] = df['close'].rolling(10).mean()
        df['ma20'] = df['close'].rolling(20).mean()
        
        kline = []
        for _, row in df.iterrows():
            kline.append([
                str(row['trade_date']),
                float(row['open']),
                float(row['close']),
                float(row['low']),
                float(row['high'])
            ])
        
        ma5 = [[str(row['trade_date']), float(row['ma5'])] for _, row in df.iterrows() if pd.notna(row['ma5'])]
        ma10 = [[str(row['trade_date']), float(row['ma10'])] for _, row in df.iterrows() if pd.notna(row['ma10'])]
        ma20 = [[str(row['trade_date']), float(row['ma20'])] for _, row in df.iterrows() if pd.notna(row['ma20'])]
        volume = [[str(row['trade_date']), float(row['vol'])] for _, row in df.iterrows()]
        
        return {
            'kline': kline,
            'ma5': ma5,
            'ma10': ma10,
            'ma20': ma20,
            'volume': volume
        }
    except Exception as e:
        print(f"获取K线失败: {e}")
        return None

def screen_stocks(pe_min=None, pe_max=None, circ_mv_min=None, circ_mv_max=None):
    """筛选股票"""
    stocks = get_stock_list()
    if not stocks:
        return []
    
    result = stocks
    if pe_min is not None:
        result = [s for s in result if s['pe'] >= pe_min]
    if pe_max is not None:
        result = [s for s in result if s['pe'] <= pe_max]
    if circ_mv_min is not None:
        result = [s for s in result if s['circ_mv'] >= circ_mv_min]
    if circ_mv_max is not None:
        result = [s for s in result if s['circ_mv'] <= circ_mv_max]
    
    return result

# ==================== 前端HTML模板 ====================

HTML_TEMPLATE = '''
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>QuantSelect - 智能选股系统</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
    <link href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.0/font/bootstrap-icons.css" rel="stylesheet">
    <script src="https://cdn.jsdelivr.net/npm/echarts@5.4.3/dist/echarts.min.js"></script>
    <style>
        :root {
            --bg-dark: #0d1117;
            --bg-card: #161b22;
            --border-color: #30363d;
            --text-primary: #e6edf3;
            --text-secondary: #8b949e;
            --color-up: #ef4444;
            --color-down: #22c55e;
        }
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Microsoft YaHei', sans-serif;
            background-color: var(--bg-dark);
            color: var(--text-primary);
            min-height: 100vh;
        }
        .sidebar {
            min-height: 100vh;
            background: linear-gradient(180deg, #0d1117 0%, #161b22 100%);
            border-right: 1px solid var(--border-color);
        }
        .sidebar .brand {
            padding: 20px;
            font-size: 22px;
            font-weight: 700;
            background: linear-gradient(135deg, #2962ff, #7c4dff);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
        }
        .sidebar .nav-link {
            color: var(--text-secondary);
            padding: 12px 20px;
            border-radius: 8px;
            margin: 4px 12px;
            cursor: pointer;
        }
        .sidebar .nav-link:hover { background: var(--bg-card); color: var(--text-primary); }
        .sidebar .nav-link.active { background: rgba(41, 98, 255, 0.15); color: #2962ff; border-left: 3px solid #2962ff; }
        .card { background: var(--bg-card); border: 1px solid var(--border-color); border-radius: 12px; margin-bottom: 20px; }
        .stock-up { color: var(--color-up) !important; }
        .stock-down { color: var(--color-down) !important; }
        .table { color: var(--text-primary); }
        .table th { border-color: var(--border-color); }
        .table td { border-color: var(--border-color); }
        .form-control, .form-select {
            background: #21262d;
            border: 1px solid var(--border-color);
            color: var(--text-primary);
        }
        .form-control:focus, .form-select:focus {
            background: #21262d;
            border-color: #2962ff;
            color: var(--text-primary);
        }
        .kline-container { height: 500px; }
        .stat-card { background: var(--bg-card); border: 1px solid var(--border-color); border-radius: 8px; padding: 15px; text-align: center; }
        .stat-card .label { color: var(--text-secondary); font-size: 12px; }
        .stat-card .value { font-size: 24px; font-weight: bold; }
        .page { display: none; }
        .page.active { display: block; }
    </style>
</head>
<body>
    <div class="container-fluid">
        <div class="row">
            <div class="col-md-2 sidebar p-0">
                <div class="brand text-center py-3">QuantSelect</div>
                <nav class="nav flex-column">
                    <a class="nav-link active" data-page="dashboard"><i class="bi bi-grid me-2"></i>市场概览</a>
                    <a class="nav-link" data-page="screener"><i class="bi bi-funnel me-2"></i>条件选股</a>
                    <a class="nav-link" data-page="chart"><i class="bi bi-graph-up me-2"></i>K线分析</a>
                    <a class="nav-link" data-page="watchlist"><i class="bi bi-star me-2"></i>自选股</a>
                </nav>
                <div class="position-absolute bottom-0 w-100 p-3">
                    <div id="apiStatus" class="text-center text-muted small">检查连接...</div>
                </div>
            </div>
            <div class="col-md-10 p-4">
                <!-- 市场概览 -->
                <div id="page-dashboard" class="page active">
                    <h4 class="mb-4"><i class="bi bi-grid me-2"></i>市场概览</h4>
                    <div class="row mb-4">
                        <div class="col-md-3"><div class="stat-card"><div class="label">上涨</div><div class="value stock-up" id="statUp">-</div></div></div>
                        <div class="col-md-3"><div class="stat-card"><div class="label">下跌</div><div class="value stock-down" id="statDown">-</div></div></div>
                        <div class="col-md-3"><div class="stat-card"><div class="label">成交额(亿)</div><div class="value" id="statAmount">-</div></div></div>
                        <div class="col-md-3"><div class="stat-card"><div class="label">涨停</div><div class="value stock-up" id="statLimitUp">-</div></div></div>
                    </div>
                    <div class="card">
                        <div class="card-body p-0">
                            <table class="table table-hover mb-0">
                                <thead><tr><th>代码</th><th>名称</th><th>现价</th><th>涨跌幅</th><th>换手率</th><th>市值</th><th>操作</th></tr></thead>
                                <tbody id="stockTableBody"></tbody>
                            </table>
                        </div>
                    </div>
                </div>
                
                <!-- 条件选股 -->
                <div id="page-screener" class="page">
                    <h4 class="mb-4"><i class="bi bi-funnel me-2"></i>条件选股</h4>
                    <div class="card">
                        <div class="card-body">
                            <div class="row g-3">
                                <div class="col-md-3"><label class="form-label">市盈率(PE)</label><div class="input-group"><input type="number" class="form-control" id="peMin" placeholder="最小"><span class="input-group-text">-</span><input type="number" class="form-control" id="peMax" placeholder="最大"></div></div>
                                <div class="col-md-3"><label class="form-label">市值(亿)</label><div class="input-group"><input type="number" class="form-control" id="mvMin" placeholder="最小"><span class="input-group-text">-</span><input type="number" class="form-control" id="mvMax" placeholder="最大"></div></div>
                                <div class="col-md-3"><label class="form-label">换手率(%)</label><input type="number" class="form-control" id="turnoverMin" placeholder="最小"></div>
                                <div class="col-md-3"><label class="form-label">&nbsp;</label><button class="btn btn-primary w-100" onclick="doScreen()"><i class="bi bi-search me-1"></i>筛选</button></div>
                            </div>
                        </div>
                    </div>
                    <div class="card mt-3">
                        <div class="card-header">筛选结果: <span id="screenCount">0</span> 只</div>
                        <div class="card-body p-0">
                            <table class="tabletable-hover mb-0">
                                <thead><tr><th>代码</th><th>名称</th><th>现价</th><th>涨跌幅</th><th>换手率</th><th>市值</th><th>操作</th></tr></thead>
                                <tbody id="screenBody"></tbody>
                            </table>
                        </div>
                    </div>
                </div>
                
                <!-- K线分析 -->
                <div id="page-chart" class="page">
                    <h4 class="mb-4"><i class="bi bi-graph-up me-2"></i>K线分析</h4>
                    <div class="card mb-3">
                        <div class="card-body">
                            <div class="row g-3 align-items-center">
                                <div class="col-auto"><label class="form-label">股票:</label></div>
                                <div class="col-auto"><input type="text" class="form-control" id="chartCode" placeholder="如: 600519.SH" style="width:150px"></div>
                                <div class="col-auto"><button class="btn btn-primary" onclick="loadChart()">加载</button></div>
                            </div>
                        </div>
                    </div>
                    <div class="card"><div class="card-body"><div id="klineChart" class="kline-container"></div></div></div>
                </div>
                
                <!-- 自选股 -->
                <div id="page-watchlist" class="page">
                    <h4 class="mb-4"><i class="bi bi-star me-2"></i>自选股</h4>
                    <div class="card">
                        <div class="card-body p-0">
                            <table class="table table-hover mb-0">
                                <thead><tr><th>代码</th><th>名称</th><th>现价</th><th>涨跌幅</th><th>操作</th></tr></thead>
                                <tbody id="watchlistBody"></tbody>
                            </table>
                            <div id="watchlistEmpty" class="text-center py-5 text-muted" style="display:none">暂无自选股</div>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    </div>
    
    <script>
        let stocks = [];
        let watchlist = JSON.parse(localStorage.getItem('watchlist') || '[]');
        let klineChart = null;
        
        // 导航
        document.querySelectorAll('.nav-link').forEach(link => {
            link.addEventListener('click', () => {
                document.querySelectorAll('.nav-link').forEach(l => l.classList.remove('active'));
                document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
                link.classList.add('active');
                document.getElementById('page-' + link.dataset.page).classList.add('active');
                if (link.dataset.page === 'dashboard') loadStocks();
                if (link.dataset.page === 'watchlist') loadWatchlist();
            });
        });
        
        // 检查API
        async function checkApi() {
            try {
                const res = await fetch('/api/health');
                const data = await res.json();
                document.getElementById('apiStatus').innerHTML = data.status === 'ok' ? 
                    '<span class="text-success">● 已连接Tushare</span>' : '<span class="text-warning">● 演示模式</span>';
            } catch(e) {
                document.getElementById('apiStatus').innerHTML = '<span class="text-warning">● 演示模式</span>';
            }
        }
        
        // 加载股票列表
        async function loadStocks() {
            try {
                const res = await fetch('/api/stocks');
                const data = await res.json();
                stocks = data.data || [];
                
                const up = stocks.filter(s => s.change_pct > 0).length;
                const down = stocks.filter(s => s.change_pct < 0).length;
                const amount = stocks.reduce((sum, s) => sum + (s.amount || 0), 0);
                const limitUp = stocks.filter(s => s.change_pct >= 9.9).length;
                
                document.getElementById('statUp').textContent = up;
                document.getElementById('statDown').textContent = down;
                document.getElementById('statAmount').textContent = (amount / 100000000).toFixed(0);
                document.getElementById('statLimitUp').textContent = limitUp;
                
                renderStockTable(stocks.slice(0, 50));
            } catch(e) { console.error(e); }
        }
        
        function renderStockTable(data) {
            const tbody = document.getElementById('stockTableBody');
            tbody.innerHTML = data.map(s => {
                const cls = s.change_pct > 0 ? 'stock-up' : s.change_pct < 0 ? 'stock-down' : '';
                const watched = watchlist.includes(s.ts_code);
                return `<tr>
                    <td>${s.ts_code}</td>
                    <td>${s.name}</td>
                    <td>${s.trade}</td>
                    <td class="${cls}">${s.change_pct > 0 ? '+' : ''}${s.change_pct.toFixed(2)}%</td>
                    <td>${s.turnover}%</td>
                    <td>${s.circ_mv}</td>
                    <td><button class="btn btn-sm ${watched ? 'text-warning' : 'btn-outline-secondary'}" onclick="toggleWatch('${s.ts_code}', '${s.name}')"><i class="bi ${watched ? 'bi-star-fill' : 'bi-star'}"></i></button></td>
                </tr>`;
            }).join('');
        }
        
        // 条件筛选
        async function doScreen() {
            const peMin = document.getElementById('peMin').value;
            const peMax = document.getElementById('peMax').value;
            const mvMin = document.getElementById('mvMin').value;
            const mvMax = document.getElementById('mvMax').value;
            const turnoverMin = document.getElementById('turnoverMin').value;
            
            let url = '/api/screen?';
            if (peMin) url += 'pe_min=' + peMin + '&';
            if (peMax) url += 'pe_max=' + peMax + '&';
            if (mvMin) url += 'circ_mv_min=' + mvMin + '&';
            if (mvMax) url += 'circ_mv_max=' + mvMax + '&';
            if (turnoverMin) url += 'turnover_min=' + turnoverMin;
            
            try {
                const res = await fetch(url);
                const data = await res.json();
                document.getElementById('screenCount').textContent = data.total || 0;
                renderStockTable(data.data || []);
            } catch(e) { console.error(e); }
        }
        
        // 自选股
        function toggleWatch(tsCode, name) {
            const idx = watchlist.indexOf(tsCode);
            if (idx > -1) { watchlist.splice(idx, 1); }
            else { watchlist.push(tsCode); localStorage.setItem('watchlist', JSON.stringify(watchlist)); }
            loadStocks();
        }
        
        function loadWatchlist() {
            const tbody = document.getElementById('watchlistBody');
            if (watchlist.length === 0) {
                tbody.innerHTML = ''; document.getElementById('watchlistEmpty').style.display = 'block';
                return;
            }
            document.getElementById('watchlistEmpty').style.display = 'none';
            const data = stocks.filter(s => watchlist.includes(s.ts_code));
            tbody.innerHTML = data.map(s => {
                const cls = s.change_pct > 0 ? 'stock-up' : s.change_pct < 0 ? 'stock-down' : '';
                return `<tr>
                    <td>${s.ts_code}</td>
                    <td>${s.name}</td>
                    <td>${s.trade}</td>
                    <td class="${cls}">${s.change_pct > 0 ? '+' : ''}${s.change_pct.toFixed(2)}%</td>
                    <td><button class="btn btn-sm btn-outline-danger" onclick="removeWatch('${s.ts_code}')"><i class="bi bi-trash"></i></button></td>
                </tr>`;
            }).join('');
        }
        
        function removeWatch(tsCode) {
            const idx = watchlist.indexOf(tsCode);
            if (idx > -1) { watchlist.splice(idx, 1); localStorage.setItem('watchlist', JSON.stringify(watchlist)); loadWatchlist(); }
        }
        
        // K线图
        async function loadChart() {
            const code = document.getElementById('chartCode').value;
            if (!code) return;
            
            try {
                const res = await fetch('/api/kline/' + code);
                const data = await res.json();
                
                if (!data.kline || data.kline.length === 0) {
                    alert('未找到数据');
                    return;
                }
                
                if (klineChart) klineChart.dispose();
                klineChart = echarts.init(document.getElementById('klineChart'));
                
                const option = {
                    tooltip: { trigger: 'axis', axisPointer: { type: 'cross' } },
                    legend: { data: ['K线', 'MA5', 'MA10', 'MA20'], textStyle: { color: '#8b949e' } },
                    grid: { left: '5%', right: '5%', top: '10%', bottom: '15%' },
                    xAxis: { type: 'category', data: data.kline.map(d => d[0]) },
                    yAxis: { scale: true, position: 'right' },
                    dataZoom: [{ type: 'inside', start: 60, end: 100 }, { show: true, type: 'slider', bottom: 10 }],
                    series: [
                        { name: 'K线', type: 'candlestick', data: data.kline.map(d => [d[1], d[2], d[3], d[4]]) },
                        { name: 'MA5', type: 'line', data: data.ma5.map(d => d[1]), smooth: true, lineStyle: { width: 1 } },
                        { name: 'MA10', type: 'line', data: data.ma10.map(d => d[1]), smooth: true, lineStyle: { width: 1 } },
                        { name: 'MA20', type: 'line', data: data.ma20.map(d => d[1]), smooth: true, lineStyle: { width: 1 } }
                    ]
                };
                klineChart.setOption(option);
            } catch(e) { console.error(e); alert('加载失败: ' + e.message); }
        }
        
        // 初始化
        checkApi();
        loadStocks();
    </script>
</body>
</html>
'''

# ==================== 路由 ====================

@app.route('/')
def index():
    return render_template_string(HTML_TEMPLATE)

@app.route('/api/health')
def health():
    try:
        # 测试Tushare连接
        df = pro.trade_cal(exchange='SSE', start_date='20240101', end_date='20240105')
        return jsonify({'status': 'ok', 'message': 'Tushare连接正常'})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)})

@app.route('/api/stocks')
def get_stocks():
    page = int(request.args.get('page', 1))
    page_size = int(request.args.get('page_size', 50))
    
    stocks = get_stock_list()
    total = len(stocks)
    start = (page - 1) * page_size
    data = stocks[start:start + page_size]
    
    return jsonify({
        'total': total,
        'data': data,
        'page': page,
        'page_size': page_size
    })

@app.route('/api/screen')
def screen():
    pe_min = request.args.get('pe_min', type=float)
    pe_max = request.args.get('pe_max', type=float)
    circ_mv_min = request.args.get('circ_mv_min', type=float)
    circ_mv_max = request.args.get('circ_mv_max', type=float)
    turnover_min = request.args.get('turnover_min', type=float)
    
    result = screen_stocks(pe_min, pe_max, circ_mv_min, circ_mv_max)
    
    # 换手率筛选
    if turnover_min:
        result = [s for s in result if s['turnover'] >= turnover_min]
    
    return jsonify({'total': len(result), 'data': result})

@app.route('/api/kline/<ts_code>')
def get_kline(ts_code):
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    freq = request.args.get('freq', 'D')
    
    data = get_kline_data(ts_code, start_date, end_date, freq)
    if data:
        return jsonify(data)
    return jsonify({'error': '获取数据失败'})

if __name__ == '__main__':
    print("=" * 50)
    print("QuantSelect 选股系统启动中...")
    print("请访问: http://localhost:5000")
    print("=" * 50)
    app.run(host='0.0.0.0', port=5000, debug=True)
