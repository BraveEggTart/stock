import akshare as ak
import threading
import time
import datetime
import pandas as pd
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

# ================= 配置全局变量 =================
# 自动获取当前月份 (格式 YYMM)
# 注意：如果是交割日当天下午，建议手动改为下个月，例如 "2601"
current_date = datetime.datetime.now()
TARGET_MONTH = current_date.strftime("%y%m") 
# ===============================================

app = FastAPI()

class MonthSetting(BaseModel):
    month: str

# 缓存拆分为两部分，避免锁冲突
cache = {
    "data": [],                 # 期权数据
    "underlying_price": 0.0,    # 指数价格
    "last_update": "初始化...", 
    "target_month": TARGET_MONTH
}

html_content = """
<!DOCTYPE html>
<html lang="zh">
<head>
    <meta charset="UTF-8">
    <title>沪深300期权极速版</title>
    <style>
        body { background-color: #0b0e11; color: #d1d4dc; font-family: -apple-system, Roboto, sans-serif; margin: 0; }
        .nav { background: #131722; padding: 15px 20px; border-bottom: 1px solid #363a45; display: flex; justify-content: space-between; align-items: center;}
        
        .control-group { display: flex; align-items: center; gap: 10px; }
        .input-dark { background: #2a2e39; border: 1px solid #363a45; color: #f0b90b; padding: 6px 10px; border-radius: 4px; width: 60px; text-align: center; font-weight: bold; }
        .btn-dark { background: #2962ff; border: none; color: white; padding: 6px 12px; border-radius: 4px; cursor: pointer; }
        
        table { width: 100%; border-collapse: collapse; font-size: 12px; table-layout: fixed;}
        
        thead tr:first-child th { padding: 8px; border-bottom: 1px solid #363a45; color: #fff; font-size: 14px; }
        thead tr:last-child th { color: #848e9c; font-weight: normal; padding: 5px; border-bottom: 1px solid #363a45; font-size: 11px;}
        
        td { padding: 6px 4px; border-bottom: 1px solid #1e222d; text-align: right; white-space: nowrap; overflow: hidden;}
        
        .strike-cell { background: #2a2e39; color: #f0b90b; font-weight: bold; text-align: center; border-left: 1px solid #363a45; border-right: 1px solid #363a45; }

        .up { color: #f23645; } 
        .down { color: #089981; } 
        .flat { color: #d1d4dc; }
        .itm-text { color: #f0b90b; font-weight: bold; } 

        tr:hover { background-color: #1e222d; }
    </style>
</head>
<body>
<div class="nav">
    <div style="display:flex; align-items:center; gap: 20px;">
        <span style="font-weight: bold; color: #f0b90b; font-size: 18px;">IO期权看板</span>
        <div class="control-group">
            <input type="text" id="month-input" class="input-dark" placeholder="YYMM">
            <button class="btn-dark" onclick="changeMonth()">Go</button>
        </div>
        <span style="font-size: 14px; color: #d1d4dc; margin-left: 15px;">
            沪深300: <span id="index-price" style="color:#f0b90b; font-weight:bold;">--</span>
        </span>
    </div>
    <div id="status" style="font-size: 12px; color: #848e9c;">初始化...</div>
</div>

<table>
    <thead>
        <tr>
            <th colspan="6" style="background:rgba(242,54,69,0.1); color:#f23645;">看涨 (Call)</th>
            <th style="width: 60px; background:#1e222d;">行权价</th>
            <th colspan="6" style="background:rgba(8,153,129,0.1); color:#089981;">看跌 (Put)</th>
        </tr>
        <tr>
            <th>买一</th> <th>卖一</th> <th>最新价</th> <th>涨跌</th> <th>幅%</th> 
            <th style="color:#f0b90b">内在价值</th>
            
            <th style="text-align:center">Strike</th>
            
            <th style="color:#f0b90b">内在价值</th>
            <th>幅%</th> <th>涨跌</th> <th>最新价</th> <th>买一</th> <th>卖一</th>
        </tr>
    </thead>
    <tbody id="table-body"></tbody>
</table>

<script>
    let currentMonth = "";

    async function changeMonth() {
        const inputVal = document.getElementById('month-input').value;
        if (!inputVal) return;
        try {
            await fetch('/api/set_month', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ month: inputVal })
            });
            // 只是视觉提示，不强行清空，等待新数据覆盖
            document.getElementById('status').innerText = "切换中...";
        } catch(e) { alert(e); }
    }

    async function fetchData() {
        try {
            const res = await fetch('/api/stocks');
            const result = await res.json();
            
            document.getElementById('status').innerText = `更新: ${result.last_update}`;
            
            const idxPrice = result.underlying_price;
            document.getElementById('index-price').innerText = idxPrice > 0 ? idxPrice.toFixed(2) : "获取中...";
            
            if (result.target_month !== currentMonth) {
                currentMonth = result.target_month;
                document.getElementById('month-input').value = currentMonth;
            }

            const tbody = document.getElementById('table-body');
            if (!result.data || result.data.length === 0) {
                 return; // 如果没有数据，保持界面不变，或显示加载中
            }

            tbody.innerHTML = result.data.map(item => {
                const c = item.call;
                const p = item.put;
                const getColor = (val) => val > 0 ? 'up' : (val < 0 ? 'down' : 'flat');
                const showIntrinsic = (val) => val > 0 ? val.toFixed(1) : '<span style="color:#363a45">-</span>';
                const itmClass = (val) => val > 0 ? 'itm-text' : '';

                return `
                <tr>
                    <td class="up">${c.bid.toFixed(1)}</td>
                    <td class="down">${c.ask.toFixed(1)}</td>
                    <td class="${getColor(c.change)}" style="font-weight:bold">${c.price.toFixed(1)}</td>
                    <td class="${getColor(c.change)}">${c.change > 0 ? '+' : ''}${c.change.toFixed(1)}</td>
                    <td class="${getColor(c.change)}">${c.percent.toFixed(1)}%</td>
                    <td class="${itmClass(c.intrinsic)}">${showIntrinsic(c.intrinsic)}</td>
                    
                    <td class="strike-cell">${item.strike}</td>
                    
                    <td class="${itmClass(p.intrinsic)}">${showIntrinsic(p.intrinsic)}</td>
                    <td class="${getColor(p.change)}">${p.percent.toFixed(1)}%</td>
                    <td class="${getColor(p.change)}">${p.change > 0 ? '+' : ''}${p.change.toFixed(1)}</td>
                    <td class="${getColor(p.change)}" style="font-weight:bold">${p.price.toFixed(1)}</td>
                    <td class="up">${p.bid.toFixed(1)}</td>
                    <td class="down">${p.ask.toFixed(1)}</td>
                </tr>
                `;
            }).join('');
        } catch (e) { console.error(e); }
    }
    
    setInterval(fetchData, 5000);
    fetchData();
</script>
</body>
</html>
"""

@app.get("/", response_class=HTMLResponse)
async def index():
    return html_content

@app.get("/api/stocks")
async def get_stocks():
    return cache

@app.post("/api/set_month")
async def set_month(setting: MonthSetting):
    global TARGET_MONTH
    TARGET_MONTH = setting.month
    cache["data"] = [] # 清空让用户感知正在切换
    return {"status": "ok"}

# ================= 辅助函数 =================

def calculate_percent(price, change):
    if price == 0 or change == 0: return 0.0
    pre_close = price - change
    return (change / pre_close) * 100 if pre_close > 0 else 0.0

# ================= 线程 1: 慢速获取指数 (每15秒) =================
def loop_fetch_index():
    print(">> 启动指数监控线程...")
    while True:
        try:
            # 这个函数会跑进度条，比较慢
            df = ak.stock_zh_index_spot_sina()
            target = df[df['名称'] == '沪深300']
            
            if not target.empty:
                new_price = float(target.iloc[0]['最新价'])
                cache["underlying_price"] = new_price
                # print(f"[Index Updated] {new_price}")
        except Exception:
            pass # 指数获取失败不影响期权
            
        time.sleep(15) # 休息时间长一点，减少阻塞感

# ================= 线程 2: 快速获取期权 (每3秒) =================
def loop_fetch_options():
    print(">> 启动期权监控线程...")
    while True:
        try:
            symbol_code = f"io{TARGET_MONTH}"
            u_price = cache["underlying_price"] # 从缓存读取最新的指数价格
            
            df = ak.option_cffex_hs300_spot_sina(symbol=symbol_code)
            
            if df is not None and not df.empty:
                data_list = []
                for _, row in df.iterrows():
                    try:
                        strike = int(row.get('行权价', 0))
                        
                        # Call
                        c_price = float(row.get('看涨合约-最新价', 0))
                        c_change = float(row.get('看涨合约-涨跌', 0))
                        c_percent = float(row.get('看涨合约-涨跌幅', 0))
                        if c_percent == 0 and c_change != 0: c_percent = calculate_percent(c_price, c_change)
                        c_intrinsic = max(0.0, u_price - strike) if u_price > 0 else 0.0

                        # Put
                        p_price = float(row.get('看跌合约-最新价', 0))
                        p_change = float(row.get('看跌合约-涨跌', 0))
                        p_percent = float(row.get('看跌合约-涨跌幅', 0))
                        if p_percent == 0 and p_change != 0: p_percent = calculate_percent(p_price, p_change)
                        p_intrinsic = max(0.0, strike - u_price) if u_price > 0 else 0.0

                        item = {
                            "strike": strike,
                            "call": {
                                "price": c_price, "change": c_change, "percent": c_percent,
                                "bid": float(row.get('看涨合约-买价', 0)), "ask": float(row.get('看涨合约-卖价', 0)),
                                "intrinsic": c_intrinsic
                            },
                            "put": {
                                "price": p_price, "change": p_change, "percent": p_percent,
                                "bid": float(row.get('看跌合约-买价', 0)), "ask": float(row.get('看跌合约-卖价', 0)),
                                "intrinsic": p_intrinsic
                            }
                        }
                        data_list.append(item)
                    except: continue
                
                # 排序并更新
                if data_list:
                    data_list.sort(key=lambda x: x['strike'])
                    cache["data"] = data_list
                    cache["last_update"] = time.strftime("%H:%M:%S")
                    cache["target_month"] = TARGET_MONTH
                    print(f"[{cache['last_update']}] {symbol_code} 更新成功: {len(data_list)} 条")
            else:
                print(f"[{time.strftime('%H:%M:%S')}] {symbol_code} 暂无数据")

        except Exception as e:
            print(f"Option Loop Error: {e}")
        
        time.sleep(5) # 快速刷新

@app.on_event("startup")
async def startup_event():
    # 启动两个独立的守护线程
    threading.Thread(target=loop_fetch_index, daemon=True).start()
    threading.Thread(target=loop_fetch_options, daemon=True).start()

if __name__ == "__main__":
    import uvicorn
    print("服务启动: http://127.0.0.1:8000")
    uvicorn.run(app, host="0.0.0.0", port=8000)