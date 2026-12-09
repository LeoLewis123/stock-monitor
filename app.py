import streamlit as st
import pandas as pd
import plotly.express as px

st.set_page_config(page_title="五步盯盘分析", layout="wide")
st.title("📈 我的量化交易日志分析")
st.write("数据每天自动从 GitHub 仓库读取并更新。")

# 读取日志（处理编码问题）
try:
    df = pd.read_csv('交易日志.csv', encoding='utf-8-sig')
except Exception as e:
    st.error(f"读取日志失败，请确保仓库根目录有 交易日志.csv 文件。错误：{e}")
    st.stop()

# 顶部指标卡
col1, col2, col3 = st.columns(3)
col1.metric("总记录数", len(df))
col2.metric("最近更新时间", df['日期'].iloc[-1] if not df.empty else "无")
col3.metric("最近动作", df['判定结论'].iloc[-1] if not df.empty else "无")

# 画一个判定结论分布图
st.subheader("历史判定分布")
if not df.empty:
    fig = px.histogram(df, x='判定结论', color='动作', barmode='group', title="各信号出现频次")
    st.plotly_chart(fig, use_container_width=True)

# 展示原始表格
st.subheader("详细数据表")
st.dataframe(df, use_container_width=True)
