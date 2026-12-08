import requests
import akshare as ak
import pandas as pd
from apscheduler.schedulers.blocking import BlockingScheduler
import time
import csv
import os

# ================= 配置区 =================
import os
FEISHU_WEBHOOK = os.environ.get("FEISHU_WEBHOOK", "")
# 你的持仓代码列表
HOLDINGS = ['600803', '603288', '603290', '002511', '000488', '002410', '002597', '000980', '001267', '300327', '300836', '159101', '512170', '159915']
# ==========================================

def send_feishu(title, text):
    """发送飞书卡片消息"""
    if "你的地址写在这里" in FEISHU_WEBHOOK:
        print("【错误】请先在代码中配置你的 FEISHU_WEBHOOK 地址！")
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
        print(f"[{time.strftime('%H:%M:%S')}] 推送成功: {title}")
    except Exception as e:
        print(f"推送失败: {e}")

def log_to_csv(date_str, time_str, action, judgment, detail):
    """把每天的数据写入CSV日志文件"""
    file_exists = os.path.isfile('交易日志.csv')
    with open('交易日志.csv', mode='a', newline='', encoding='utf-8-sig') as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow(['日期', '时间', '动作', '判定结论', '细节/数据'])
        writer.writerow([date_str, time_str, action, judgment, detail])

# ================= 五个时间点的核心逻辑 =================

def run_0920():
    """1. 盘前5分钟：外围信号"""
    try:
        # 已修复：接口名改为 index_us_daily_sina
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
        log_to_csv(today, "09:20", "盘前定调", verdict, f"纳指{nasdaq_chg:+.2f}%, 标普{sp_chg:+.2f}%")
        send_feishu("【09:20 盘前定调】", text)
    except Exception as e:
        send_feishu("【09:20 盘前定调】", f"外围数据获取失败：{str(e)}")

def run_0926():
    """2. 9:25竞价：成交额前十"""
    try:
        df = ak.stock_zh_a_spot_sina()
        top10 = df.sort_values(by='成交额', ascending=False).head(10)
        growth_count = 0
        details = []
        
        # 已优化：扩充了科技成长的关键词
        growth_keywords = ['科技', '半导体', '芯片', '软件', '电子', '通信', '光模块', '算力', '信创', '服务器', '人工智能', '智能', '信息', '长城', '旭创', '易盛']
        safe_keywords = ['银行', '保险', '公用', '黄金', '煤炭', '电力', '石油', '石化']
        
        for _, row in top10.iterrows():
            name = row['名称']
            amount = row['成交额'] / 100000000
            if any(k in name for k in growth_keywords):
                style = '成长'; growth_count += 1
            elif any(k in name for k in safe_keywords):
                style = '避险'
            else:
                style = '其他'
            details.append(f"{name}({style}): {amount:.1f}亿")
            
        if growth_count >= 6:
            verdict = "进攻"; advice = "资金主动进攻题材，可跟随主线。"
        elif growth_count <= 2:
            verdict = "防守"; advice = "资金偏避险，以观望、低吸为主。"
        else:
            verdict = "分歧"; advice = "方向不集中，只做个股结构。"
            
        text = f"**判定：{verdict}**\n\n**前十成交额：**\n" + "\n".join(details) + f"\n\n**建议：** {advice}"
        
        today = time.strftime('%Y-%m-%d')
        log_to_csv(today, "09:26", "竞价方向", verdict, " | ".join(details[:3]))
        send_feishu("【09:26 竞价方向】", text)
    except Exception as e:
        send_feishu("【09:26 竞价方向】", f"获取失败：{str(e)}")

def run_1132():
    """3. 11:30：早盘板块强弱"""
    details = []
    verdict = "监控中"
    
    # 优先尝试：同花顺行业板块（更稳定，不容易封IP）
    try:
        df = ak.stock_board_industry_summary_ths()
        # 兼容同花顺的列名：一般叫 '板块' 或 '名称'，涨跌幅叫 '涨跌幅'
        name_col = '板块' if '板块' in df.columns else '名称'
        top5 = df.sort_values(by='涨跌幅', ascending=False).head(5)
        for _, row in top5.iterrows():
            details.append(f"{row[name_col]}: {row['涨跌幅']:+.2f}%")
        print("同花顺板块获取成功")
    except Exception as e:
        print(f"同花顺接口失败，尝试东方财富: {e}")
        # 备用尝试：东方财富行业板块
        try:
            time.sleep(1) # 稍微停顿
            df = ak.stock_board_industry_name_em()
            top5 = df.sort_values(by='涨跌幅', ascending=False).head(5)
            for _, row in top5.iterrows():
                details.append(f"{row['板块名称']}: {row['涨跌幅']:+.2f}%")
            print("东方财富板块获取成功")
        except Exception as e2:
            raise Exception(f"同花顺与东财接口均失败: {e2}")

    text = "**早盘领涨板块：**\n" + "\n".join(details) + "\n\n**判定**：请结合个股观察是否出现冲高回落（诱多）。"
    
    today = time.strftime('%Y-%m-%d')
    log_to_csv(today, "11:32", "早盘板块", "板块监控", " | ".join(details))
    send_feishu("【11:32 早盘板块】", text)
def run_1302():
    """4. 13:00：龙头情绪确认"""
    try:
        time.sleep(2)
        today_str = time.strftime('%Y%m%d')
        df = ak.stock_zt_pool_em(date=today_str)
        
        if df.empty:
            send_feishu("【13:02 龙头情绪】", "今日暂无涨停数据，市场情绪极弱。")
            return
            
        max_board = df['连板数'].max()
        zt_count = len(df)
        leaders = df[df['连板数'] == max_board]['名称'].tolist()[:3]
        leader_str = "、".join(leaders)
        
        if max_board >= 3 and zt_count >= 40:
            verdict = "情绪强"; advice = "高标龙头未倒，可继续关注主线的低吸机会。"
        elif max_board <= 2 or zt_count < 20:
            verdict = "情绪弱"; advice = "连板高度受限，避免追高，以处理持仓为主。"
        else:
            verdict = "情绪中"; advice = "局部有赚钱效应，关注核心标的即可。"
            
        text = f"**最高连板**：{max_board}板 ({leader_str})\n**涨停数量**：{zt_count}家\n\n**判定**：{verdict}\n**建议：** {advice}"
        
        today = time.strftime('%Y-%m-%d')
        log_to_csv(today, "13:02", "龙头情绪", verdict, f"最高{max_board}板, 涨停{zt_count}家")
        send_feishu("【13:02 龙头情绪】", text)
    except Exception as e:
        send_feishu("【13:02 龙头情绪】", f"情绪数据获取失败（可能被东财限流）：{str(e)[:50]}")

def run_1515():
    """5. 收盘复盘"""
    try:
        df = ak.stock_zh_a_spot_sina() 
        try:
            sse_df = ak.stock_summary_sse()
            szse_df = ak.stock_summary_szse()
            total_amount = (sse_df['成交金额'].sum() + szse_df['成交金额'].sum()) / 100000000
        except Exception:
            total_amount = df['成交额'].sum() / 100000000
            
        # ================= 新增：自动获取名称字典 =================
        name_dict = {}
        # 1. 从全市场股票实时行情中提取股票名称
        for _, r in df.iterrows():
            raw_code = str(r['代码'])
            pure_code = raw_code[2:] if len(raw_code) > 6 else raw_code
            name_dict[pure_code] = r['名称']
            
        # 2. 提取 ETF 名称（单独拉取新浪ETF列表，防止漏掉 ETF）
        etf_codes = [c for c in HOLDINGS if c.startswith('51') or c.startswith('15') or c.startswith('56')]
        if etf_codes:
            try:
                df_etf_sina = ak.fund_etf_category_sina(symbol="ETF基金")
                for _, r in df_etf_sina.iterrows():
                    raw_code = str(r['代码'])
                    pure_code = raw_code[2:] if len(raw_code) > 6 else raw_code
                    name_dict[pure_code] = r['名称']
            except Exception as e:
                print(f"补充ETF名称失败: {e}")
        # ==========================================================

        text = f"**量能：** 全市场 {total_amount:.0f} 亿\n\n**持仓校验：**\n"
        
        for code in HOLDINGS:
            try:
                if code.startswith('51') or code.startswith('15') or code.startswith('56'):
                    prefix = "sh" if code.startswith('5') else "sz"
                    hist = ak.fund_etf_hist_sina(symbol=f"{prefix}{code}")
                    if hist.empty: raise Exception("ETF返回数据为空")
                else:
                    prefix = "sh" if code.startswith('6') else "sz"
                    hist = None
                    try:
                        hist = ak.stock_zh_a_hist_tx(symbol=f"{prefix}{code}", adjust="qfq")
                    except Exception:
                        hist = ak.stock_zh_a_daily(symbol=f"{prefix}{code}", adjust="qfq")

                if len(hist) < 20:
                    raise Exception(f"历史数据不足20天(仅{len(hist)}天)")

                close_col = 'close' if 'close' in hist.columns else '收盘'
                close = hist[close_col].iloc[-1]
                ma5 = hist[close_col].rolling(5).mean().iloc[-1]
                ma20 = hist[close_col].rolling(20).mean().iloc[-1]
                
                if close > ma5 and ma5 > ma20:
                    tag = "趋势健康"
                elif close < ma20:
                    tag = "趋势走弱"
                else:
                    tag = "趋势中性"
                
                # ================= 修改输出，带上名称 =================
                # 从字典中取名字，取不到就显示“未知”
                stock_name = name_dict.get(code, "未知")
                text += f"- **{stock_name}** ({code}): 收盘 {close:.2f}，{tag}\n"
            except Exception as e:
                text += f"- {code}: 获取失败 ({str(e)[:50]})\n"
                
        text += "\n**明日策略（请修改）：**\n- 整体仓位：防守日次日不主动加仓。"
        
        today = time.strftime('%Y-%m-%d')
        log_to_csv(today, "15:15", "收盘复盘", "复盘完成", f"大盘成交额: {total_amount:.0f}亿")
        send_feishu("【15:15 收盘复盘】", text)
    except Exception as e:
        send_feishu("【15:15 收盘复盘】", f"报错：{str(e)}")
# ================= 运行与调度控制 =================

def test_all():
    print("=== 开始手动测试全部 5 个推送 ===")
    run_0920()
    time.sleep(1)
    run_0926()
    time.sleep(1)
    run_1132()
    time.sleep(1)
    run_1302()
    time.sleep(1)
    run_1515()
    print("=== 测试结束，请查看飞书 ===")

if __name__ == '__main__':
    import sys
    # 如果在云端运行，或者手动传了参数
    if len(sys.argv) > 1:
        mode = sys.argv[1]
        if mode == 'test' or mode == '1':
            test_all()
        elif mode == '2':
            print("定时任务启动...")
            scheduler = BlockingScheduler(timezone="Asia/Shanghai")
            scheduler.add_job(run_0920, 'cron', day_of_week='mon-fri', hour=9, minute=20)
            scheduler.add_job(run_0926, 'cron', day_of_week='mon-fri', hour=9, minute=26)
            scheduler.add_job(run_1132, 'cron', day_of_week='mon-fri', hour=11, minute=32)
            scheduler.add_job(run_1302, 'cron', day_of_week='mon-fri', hour=13, minute=2)
            scheduler.add_job(run_1515, 'cron', day_of_week='mon-fri', hour=15, minute=15)
            scheduler.start()
    else:
        # 本地双击或直接运行 python monitor.py 时的默认逻辑
        print("请选择运行模式：")
        print("1. 测试模式（立刻发送5张卡片）")
        print("2. 定时模式（挂在后台，每天按时发送）")
        mode = input("请输入 1 或 2，然后按回车: ")
        if mode == '1':
            test_all()
        elif mode == '2':
            print("定时任务启动...")
            scheduler = BlockingScheduler(timezone="Asia/Shanghai")
            scheduler.add_job(run_0920, 'cron', day_of_week='mon-fri', hour=9, minute=20)
            scheduler.add_job(run_0926, 'cron', day_of_week='mon-fri', hour=9, minute=26)
            scheduler.add_job(run_1132, 'cron', day_of_week='mon-fri', hour=11, minute=32)
            scheduler.add_job(run_1302, 'cron', day_of_week='mon-fri', hour=13, minute=2)
            scheduler.add_job(run_1515, 'cron', day_of_week='mon-fri', hour=15, minute=15)
            scheduler.start()
