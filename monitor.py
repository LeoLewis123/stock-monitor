import requests
import akshare as ak
import pandas as pd
from apscheduler.schedulers.blocking import BlockingScheduler
import time
import os
import sys
import csv
import yaml

# ================= 配置区 =================
# 优先从环境变量读取（云端运行），如果没有则读取本地
FEISHU_WEBHOOK = os.environ.get("FEISHU_WEBHOOK", "你的本地飞书Webhook")

# 飞书应用凭证（用于写入多维表格）
FEISHU_APP_ID = os.environ.get("FEISHU_APP_ID", "")
FEISHU_APP_SECRET = os.environ.get("FEISHU_APP_SECRET", "")
# 这里填你网址里 wiki/ 后面的那串（比如 wikcn...）
FEISHU_WIKI_TOKEN = os.environ.get("FEISHU_WIKI_TOKEN", "")
FEISHU_TABLE_ID = os.environ.get("FEISHU_TABLE_ID", "")

# 读取配置文件（产品化核心：持仓列表）
try:
    with open("config.yaml", "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)
        HOLDINGS = config.get("holdings", [])
except Exception as e:
    print(f"读取 config.yaml 失败: {e}，将使用空列表")
    HOLDINGS = []
# ==========================================

# 全局缓存飞书 Token
_tenant_access_token = None

def get_feishu_token():
    """获取飞书自建应用 Token"""
    global _tenant_access_token
    if _tenant_access_token:
        return _tenant_access_token
    url = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
    payload = {"app_id": FEISHU_APP_ID, "app_secret": FEISHU_APP_SECRET}
    try:
        res = requests.post(url, json=payload).json()
        if res.get("code") == 0:
            _tenant_access_token = res.get("tenant_access_token")
            return _tenant_access_token
        else:
            # 如果拿不到 Token，把飞书的完整拒绝原因发给你！
            send_feishu("【写表格诊断】", f"获取Token失败！\n错误码: {res.get('code')}\n错误信息: {res.get('msg')}\n(提示: 10003是ID错, 10014是Secret错, 99991663是没发布)")
            return None
    except Exception as e:
        send_feishu("【写表格诊断】", f"请求飞书接口网络异常: {e}")
        return None

def send_feishu(title, text):
    """发送飞书卡片消息"""
    if "你的本地" in FEISHU_WEBHOOK or not FEISHU_WEBHOOK:
        return
    payload = {
        "msg_type": "interactive",
        "card": {
            "config": {"wide_screen_mode": True},
            "header": {"title": {"content": title, "tag": "plain_text"}, "template": "blue"},
            "elements": [{"tag": "markdown", "content": text}]
        }
    }
    try:
        requests.post(FEISHU_WEBHOOK, json=payload)
    except Exception as e:
        print(f"飞书推送失败: {e}")

def log_to_bitable(date_str, time_str, action, judgment, detail):
    """写入飞书多维表格，兼容 wiki 链接（带强力报错）"""
    try:
        # 本地也保留一份 CSV 备份
        file_exists = os.path.isfile('交易日志.csv')
        with open('交易日志.csv', mode='a', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f)
            if not file_exists:
                writer.writerow(['日期', '时间', '动作', '判定结论', '细节/数据'])
            writer.writerow([date_str, time_str, action, judgment, detail])

        # ================= 强力诊断区域 =================
        # 1. 检查环境变量是否读取到了
        if not FEISHU_APP_ID or not FEISHU_WIKI_TOKEN:
            send_feishu("【写表格诊断】", f"环境变量没拿到！\nAPP_ID: {bool(FEISHU_APP_ID)}\nWIKI_TOKEN: {bool(FEISHU_WIKI_TOKEN)}")
            return

        # 2. 获取 Token
        token = get_feishu_token()
        if not token:
            send_feishu("【写表格诊断】", "获取飞书 Token 失败！请检查 App ID 和 Secret 是否正确，或权限是否发布。")
            return
        
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        
        # 3. 解析 Wiki Token
        actual_app_token = FEISHU_WIKI_TOKEN
        if FEISHU_WIKI_TOKEN.startswith("wik"):
            url_node = f"https://open.feishu.cn/open-apis/wiki/v2/spaces/get_node?token={FEISHU_WIKI_TOKEN}"
            res_node = requests.get(url_node, headers=headers).json()
            if res_node.get("code") == 0:
                actual_app_token = res_node["data"]["node"]["obj_token"]
            else:
                send_feishu("【写表格诊断】", f"解析 Wiki 失败！\n错误码: {res_node.get('code')}\n错误信息: {res_node.get('msg')}\n(通常是因为没开知识库权限或没把应用加为表格协作者)")
                return
        
        # 4. 写入数据
        timestamp = int(time.mktime(time.strptime(date_str, "%Y-%m-%d")) * 1000)
        url_record = f"https://open.feishu.cn/open-apis/bitable/v1/apps/{actual_app_token}/tables/{FEISHU_TABLE_ID}/records"
        payload = {
            "fields": {
                "日期": timestamp,
                "时间": time_str,
                "动作": action,
                "判定结论": judgment,
                "细节/数据": detail
            }
        }
        res_record = requests.post(url_record, headers=headers, json=payload)
        res_json = res_record.json()
        
        if res_json.get("code") != 0:
            # 如果失败，直接把飞书返回的详细错误发过来！
            send_feishu("【写表格诊断】", f"写入失败！\n错误码: {res_json.get('code')}\n错误信息: {res_json.get('msg')}\n可能原因: 表格没加协作者、表头名字不对、或日期格式错误。")
        else:
            # 成功也发个提示，证明真的写进去了
            print(f"成功写入表格: {action}")
            
    except Exception as e:
        send_feishu("【写表格诊断】", f"发生致命异常: {str(e)}")

# ================= 五个时间点的核心逻辑 =================

def run_0920():
    try:
        df_nasdaq = ak.index_us_daily_sina(symbol=".IXIC")
        df_dow = ak.index_us_daily_sina(symbol=".DJI")
        df_sp = ak.index_us_daily_sina(symbol=".INX")
        nasdaq_chg = (df_nasdaq.iloc[-1]['close'] / df_nasdaq.iloc[-2]['close'] - 1) * 100
        dow_chg = (df_dow.iloc[-1]['close'] / df_dow.iloc[-2]['close'] - 1) * 100
        sp_chg = (df_sp.iloc[-1]['close'] / df_sp.iloc[-2]['close'] - 1) * 100
        
        if nasdaq_chg >= 0.5 and sp_chg >= 0.5 and dow_chg >= 0.5:
            verdict = "积极"; advice = "三大外围回暖，今日题材容错率较高。"
        elif nasdaq_chg <= -0.8 or sp_chg <= -0.8:
            verdict = "防守"; advice = "外围集体走弱，降低操作预期，杜绝追高。"
        else:
            verdict = "中性"; advice = "外围涨跌互现，按个股自身结构操作。"

        text = f"**纳指**: {nasdaq_chg:+.2f}%\n**标普**: {sp_chg:+.2f}%\n**道指**: {dow_chg:+.2f}%\n\n**判定**：{verdict}\n**建议：** {advice}"
        today = time.strftime('%Y-%m-%d')
        log_to_bitable(today, "09:20", "盘前定调", verdict, f"纳指{nasdaq_chg:+.2f}%, 标普{sp_chg:+.2f}%")
        send_feishu("【09:20 盘前定调】", text)
    except Exception as e:
        send_feishu("【09:20 盘前定调】", f"外围数据获取失败：{str(e)}")

def run_0926():
    """2. 9:25竞价：成交额前十"""
    df = None
    # 1. 优先尝试新浪接口，失败重试 2 次
    for i in range(3):
        try:
            df = ak.stock_zh_a_spot_sina()
            break
        except Exception as e:
            print(f"新浪接口超时，第 {i+1} 次重试... 错误：{e}")
            time.sleep(3)
            
    # 2. 如果新浪彻底失败，切换到东方财富接口（云端每天只跑一次，不会限流）
    if df is None:
        print("新浪接口彻底失败，切换到东方财富...")
        try:
            df = ak.stock_zh_a_spot_em()
        except Exception as e:
            send_feishu("【09:26 竞价方向】", f"新浪与东财接口均超时，无法获取数据。")
            return

    try:
        top10 = df.sort_values(by='成交额', ascending=False).head(10)
        growth_count = 0
        details = []
        growth_keywords = ['科技', '半导体', '芯片', '软件', '电子', '通信', '光模块', '算力', '信创', '服务器', '人工智能', '智能', '信息', '长城', '旭创', '易盛']
        safe_keywords = ['银行', '保险', '公用', '黄金', '煤炭', '电力', '石油', '石化']
        
        for _, row in top10.iterrows():
            name = row['名称']; amount = row['成交额'] / 100000000
            if any(k in name for k in growth_keywords): style = '成长'; growth_count += 1
            elif any(k in name for k in safe_keywords): style = '避险'
            else: style = '其他'
            details.append(f"{name}({style}): {amount:.1f}亿")
            
        if growth_count >= 6: verdict = "进攻"; advice = "资金主动进攻题材，可跟随主线。"
        elif growth_count <= 2: verdict = "防守"; advice = "资金偏避险，以观望、低吸为主。"
        else: verdict = "分歧"; advice = "方向不集中，只做个股结构。"
            
        text = f"**判定：{verdict}**\n\n**前十成交额：**\n" + "\n".join(details) + f"\n\n**建议：** {advice}"
        today = time.strftime('%Y-%m-%d')
        log_to_bitable(today, "09:26", "竞价方向", verdict, " | ".join(details[:3]))
        send_feishu("【09:26 竞价方向】", text)
    except Exception as e:
        send_feishu("【09:26 竞价方向】", f"数据处理失败：{str(e)}")

def run_1132():
    details = []; verdict = "监控中"
    try:
        try:
            df = ak.stock_board_industry_summary_ths()
            name_col = '板块' if '板块' in df.columns else '名称'
            top5 = df.sort_values(by='涨跌幅', ascending=False).head(5)
            for _, row in top5.iterrows(): details.append(f"{row[name_col]}: {row['涨跌幅']:+.2f}%")
        except:
            time.sleep(1)
            df = ak.stock_board_industry_name_em()
            top5 = df.sort_values(by='涨跌幅', ascending=False).head(5)
            for _, row in top5.iterrows(): details.append(f"{row['板块名称']}: {row['涨跌幅']:+.2f}%")
            
        text = "**早盘领涨板块：**\n" + "\n".join(details) + "\n\n**判定**：请结合个股观察是否出现冲高回落（诱多）。"
        today = time.strftime('%Y-%m-%d')
        log_to_bitable(today, "11:32", "早盘板块", "板块监控", " | ".join(details))
        send_feishu("【11:32 早盘板块】", text)
    except Exception as e:
        send_feishu("【11:32 早盘板块】", f"板块数据获取失败：{str(e)[:50]}")

def run_1302():
    try:
        time.sleep(2); today_str = time.strftime('%Y%m%d')
        df = ak.stock_zt_pool_em(date=today_str)
        if df.empty:
            send_feishu("【13:02 龙头情绪】", "今日暂无涨停数据，市场情绪极弱。"); return
        max_board = df['连板数'].max(); zt_count = len(df)
        leaders = df[df['连板数'] == max_board]['名称'].tolist()[:3]; leader_str = "、".join(leaders)
        
        if max_board >= 3 and zt_count >= 40: verdict = "情绪强"; advice = "高标龙头未倒，可继续关注主线的低吸机会。"
        elif max_board <= 2 or zt_count < 20: verdict = "情绪弱"; advice = "连板高度受限，避免追高，以处理持仓为主。"
        else: verdict = "情绪中"; advice = "局部有赚钱效应，关注核心标的即可。"
            
        text = f"**最高连板**：{max_board}板 ({leader_str})\n**涨停数量**：{zt_count}家\n\n**判定**：{verdict}\n**建议：** {advice}"
        today = time.strftime('%Y-%m-%d')
        log_to_bitable(today, "13:02", "龙头情绪", verdict, f"最高{max_board}板, 涨停{zt_count}家")
        send_feishu("【13:02 龙头情绪】", text)
    except Exception as e:
        send_feishu("【13:02 龙头情绪】", f"情绪数据获取失败：{str(e)[:50]}")

def run_1515():
    """5. 收盘复盘"""
    try:
        # ===== 替换的部分：加了容错处理 =====
        try:
            df = ak.stock_zh_a_spot_sina()
        except Exception:
            print("复盘新浪接口超时，切换东财...")
            df = ak.stock_zh_a_spot_em()
        # =====================================

        try:
            sse_df = ak.stock_summary_sse(); szse_df = ak.stock_summary_szse()
            total_amount = (sse_df['成交金额'].sum() + szse_df['成交金额'].sum()) / 100000000
        except Exception:
            total_amount = df['成交额'].sum() / 100000000
            
        name_dict = {}
        for _, r in df.iterrows():
            raw_code = str(r['代码']); pure_code = raw_code[2:] if len(raw_code) > 6 else raw_code
            name_dict[pure_code] = r['名称']
            
        etf_codes = [c for c in HOLDINGS if c.startswith('51') or c.startswith('15') or c.startswith('56')]
        if etf_codes:
            try:
                df_etf_sina = ak.fund_etf_category_sina(symbol="ETF基金")
                for _, r in df_etf_sina.iterrows():
                    raw_code = str(r['代码']); pure_code = raw_code[2:] if len(raw_code) > 6 else raw_code
                    name_dict[pure_code] = r['名称']
            except: pass

        text = f"**量能：** 全市场 {total_amount:.0f} 亿\n\n**持仓校验：**\n"
        for code in HOLDINGS:
            try:
                if code.startswith('51') or code.startswith('15') or code.startswith('56'):
                    prefix = "sh" if code.startswith('5') else "sz"
                    hist = ak.fund_etf_hist_sina(symbol=f"{prefix}{code}")
                else:
                    prefix = "sh" if code.startswith('6') else "sz"
                    hist = ak.stock_zh_a_hist_tx(symbol=f"{prefix}{code}", adjust="qfq")
                
                if len(hist) < 20: raise Exception("数据不足")
                close_col = 'close' if 'close' in hist.columns else '收盘'
                close = hist[close_col].iloc[-1]
                ma5 = hist[close_col].rolling(5).mean().iloc[-1]
                ma20 = hist[close_col].rolling(20).mean().iloc[-1]
                
                if close > ma5 and ma5 > ma20: tag = "趋势健康"
                elif close < ma20: tag = "趋势走弱"
                else: tag = "趋势中性"
                text += f"- **{name_dict.get(code, '未知')}** ({code}): 收盘 {close:.2f}，{tag}\n"
            except Exception as e:
                text += f"- {code}: 获取失败 ({str(e)[:30]})\n"
                
        text += "\n**明日策略（请修改）：**\n- 整体仓位：防守日次日不主动加仓。"
        today = time.strftime('%Y-%m-%d')
        log_to_bitable(today, "15:15", "收盘复盘", "复盘完成", f"大盘成交额: {total_amount:.0f}亿")
        send_feishu("【15:15 收盘复盘】", text)
    except Exception as e:
        send_feishu("【15:15 收盘复盘】", f"报错：{str(e)}")

def test_all():
    run_0920(); time.sleep(1)
    run_0926(); time.sleep(1)
    run_1132(); time.sleep(1)
    run_1302(); time.sleep(1)
    run_1515()

if __name__ == '__main__':
    arg = sys.argv[1] if len(sys.argv) > 1 else None
    if arg == '0920': run_0920()
    elif arg == '0926': run_0926()
    elif arg == '1132': run_1132()
    elif arg == '1302': run_1302()
    elif arg == '1515': run_1515()
    elif arg == 'test' or arg == '1': test_all()
    else:
        mode = input("请输入 1 (测试模式) 或 2 (本地挂机): ")
        if mode == '1':
            test_all()
        elif mode == '2':
            scheduler = BlockingScheduler(timezone="Asia/Shanghai")
            scheduler.add_job(run_0920, 'cron', day_of_week='mon-fri', hour=9, minute=20)
            scheduler.add_job(run_0926, 'cron', day_of_week='mon-fri', hour=9, minute=26)
            scheduler.add_job(run_1132, 'cron', day_of_week='mon-fri', hour=11, minute=32)
            scheduler.add_job(run_1302, 'cron', day_of_week='mon-fri', hour=13, minute=2)
            scheduler.add_job(run_1515, 'cron', day_of_week='mon-fri', hour=15, minute=15)
            scheduler.start()
