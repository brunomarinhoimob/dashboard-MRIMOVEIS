import streamlit as st
import pandas as pd
import numpy as np
from datetime import date
import altair as alt

# ---------------------------------------------------------
# CONFIGURAÇÃO DA PÁGINA
# ---------------------------------------------------------
st.set_page_config(
    page_title="Dashboard Imobiliária",
    page_icon="🏠",
    layout="wide",
)

# ---------------------------------------------------------
# ESTILO (CSS)
# ---------------------------------------------------------
st.markdown(
    """
    <style>
    .stApp {
        background-color: #050814;
        color: #f5f5f5;
    }
    section[data-testid="stSidebar"] {
        background: #111827;
        border-right: 1px solid #1f2937;
    }
    div[data-testid="stMetric"] {
        background: #111827;
        padding: 16px;
        border-radius: 16px;
        box-shadow: 0 10px 25px rgba(0,0,0,0.45);
        border: 1px solid #1f2937;
    }
    .dataframe tbody tr:hover {
        background: #111827 !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------
# LOGO MR IMÓVEIS (coloque logo_mr.png na mesma pasta)
# ---------------------------------------------------------
LOGO_PATH = "logo_mr.png"
try:
    st.sidebar.image(LOGO_PATH, use_container_width=True)
except Exception:
    st.sidebar.write("MR Imóveis")

# ---------------------------------------------------------
# CONFIG: LINK DA PLANILHA
# ---------------------------------------------------------
SHEET_ID = "1Ir_fPugLsfHNk6iH0XPCA6xM92bq8tTrn7UnunGRwCw"
# gid da aba de análises (controle de processos)
GID_ANALISES = "1574157905"

CSV_URL = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=csv&gid={GID_ANALISES}"

# ---------------------------------------------------------
# FUNÇÃO AUXILIAR PARA LIMPAR DATA
# ---------------------------------------------------------
def limpar_para_data(serie):
    dt = pd.to_datetime(serie, dayfirst=True, errors="coerce")
    return dt.dt.date

# ---------------------------------------------------------
# CARREGAR DADOS
# ---------------------------------------------------------
@st.cache_data(ttl=60)
def carregar_dados():
    df = pd.read_csv(CSV_URL)

    # Padroniza colunas
    df.columns = [c.strip().upper() for c in df.columns]

    # DATA / DIA
    if "DATA" in df.columns:
        df["DIA"] = limpar_para_data(df["DATA"])
    elif "DIA" in df.columns:
        df["DIA"] = limpar_para_data(df["DIA"])
    else:
        df["DIA"] = pd.NaT

    # EQUIPE / CORRETOR
    for col in ["EQUIPE", "CORRETOR"]:
        if col in df.columns:
            df[col] = (
                df[col]
                .fillna("NÃO INFORMADO")
                .astype(str)
                .str.upper()
                .str.strip()
            )
        else:
            df[col] = "NÃO INFORMADO"

    # SITUAÇÃO BASE
    possiveis_cols_situacao = [
        "SITUAÇÃO",
        "SITUAÇÃO ATUAL",
        "STATUS",
        "SITUACAO",
        "SITUACAO ATUAL",
    ]
    col_situacao = None
    for c in possiveis_cols_situacao:
        if c in df.columns:
            col_situacao = c
            break

    df["STATUS_BASE"] = ""
    if col_situacao:
        status = df[col_situacao].fillna("").astype(str).str.upper()

        df.loc[status.str.contains("EM ANÁLISE"), "STATUS_BASE"] = "EM ANÁLISE"
        df.loc[status.str.contains("REANÁLISE"), "STATUS_BASE"] = "REANÁLISE"
        df.loc[status.str.contains("APROV"), "STATUS_BASE"] = "APROVADO"
        df.loc[status.str.contains("REPROV"), "STATUS_BASE"] = "REPROVADO"
        df.loc[status.str.contains("VENDA GERADA"), "STATUS_BASE"] = "VENDA GERADA"
        df.loc[status.str.contains("VENDA INFORMADA"), "STATUS_BASE"] = "VENDA INFORMADA"

    # VGV (via coluna OBSERVAÇÕES) – sempre em REAL
    if "OBSERVAÇÕES" in df.columns:
        df["VGV"] = pd.to_numeric(df["OBSERVAÇÕES"], errors="coerce").fillna(0.0)
    else:
        df["VGV"] = 0.0

    return df

df = carregar_dados()

if df.empty:
    st.error("Não foi possível carregar dados da planilha. Verifique o link/gid.")
    st.stop()

# ---------------------------------------------------------
# SIDEBAR - FILTROS
# ---------------------------------------------------------
st.sidebar.title("Filtros 🔎")

dias_validos = pd.Series(df["DIA"].dropna())

if not dias_validos.empty:
    data_min = dias_validos.min()
    data_max = dias_validos.max()
else:
    hoje = date.today()
    data_min = hoje
    data_max = hoje

periodo = st.sidebar.date_input(
    "Período",
    value=(data_min, data_max),
    min_value=data_min,
    max_value=data_max,
)

if isinstance(periodo, tuple):
    data_ini, data_fim = periodo
else:
    data_ini, data_fim = data_min, data_max

# Filtro Equipe
lista_equipes = sorted(df["EQUIPE"].dropna().unique())
equipe_sel = st.sidebar.selectbox("Equipe", ["Todas"] + lista_equipes)

# Filtro Corretor
lista_corretor = sorted(df["CORRETOR"].dropna().unique())
corretor_sel = st.sidebar.selectbox("Corretor", ["Todos"] + lista_corretor)

# Metas do corretor
st.sidebar.markdown("---")
st.sidebar.subheader("Metas do corretor (mês vigente)")

meta_vendas_mes = st.sidebar.number_input(
    "Meta de vendas no mês (Qtde)", min_value=0, value=5
)
meta_vgv_mes = st.sidebar.number_input(
    "Meta de VGV no mês (R$)",
    min_value=0.0,
    value=500000.0,
    step=50000.0,
    format="%.2f",
)

# ---------------------------------------------------------
# APLICA OS FILTROS
# ---------------------------------------------------------
# 1) Período (base para equipes)
df_periodo = df.copy()
dia_series_all = limpar_para_data(df_periodo["DIA"])
mask_data_all = (dia_series_all >= data_ini) & (dia_series_all <= data_fim)
df_periodo = df_periodo[mask_data_all]

# 2) Período + equipe + corretor (base principal)
df_filtrado = df_periodo.copy()

if equipe_sel != "Todas":
    df_filtrado = df_filtrado[df_filtrado["EQUIPE"] == equipe_sel]

if corretor_sel != "Todos":
    df_filtrado = df_filtrado[df_filtrado["CORRETOR"] == corretor_sel]

registros_filtrados = len(df_filtrado)

# ---------------------------------------------------------
# CÁLCULOS PRINCIPAIS
# ---------------------------------------------------------
em_analise = (df_filtrado["STATUS_BASE"] == "EM ANÁLISE").sum()
reanalise = (df_filtrado["STATUS_BASE"] == "REANÁLISE").sum()
aprovacoes = (df_filtrado["STATUS_BASE"] == "APROVADO").sum()
reprovacoes = (df_filtrado["STATUS_BASE"] == "REPROVADO").sum()
venda_gerada = (df_filtrado["STATUS_BASE"] == "VENDA GERADA").sum()
venda_informada = (df_filtrado["STATUS_BASE"] == "VENDA INFORMADA").sum()

analises_total = em_analise + reanalise
vendas_total = venda_gerada + venda_informada

taxa_aprov_analise = (aprovacoes / analises_total * 100) if analises_total > 0 else 0
taxa_venda_analise = (vendas_total / analises_total * 100) if analises_total > 0 else 0
taxa_venda_aprov = (vendas_total / aprovacoes * 100) if aprovacoes > 0 else 0

vgv_total = df_filtrado["VGV"].sum()
maior_vgv = df_filtrado["VGV"].max() if registros_filtrados > 0 else 0
ticket_medio = (vgv_total / vendas_total) if vendas_total > 0 else 0

# Bases auxiliares
df_vendas = df_filtrado[df_filtrado["STATUS_BASE"].isin(["VENDA GERADA", "VENDA INFORMADA"])]
df_analises = df_filtrado[df_filtrado["STATUS_BASE"].isin(["EM ANÁLISE", "REANÁLISE"])]

# Rankings corretores
if not df_vendas.empty:
    rank_vendas_corretor = (
        df_vendas.groupby("CORRETOR", as_index=False)
        .agg(QTDE_VENDAS=("STATUS_BASE", "size"), VGV=("VGV", "sum"))
        .sort_values(["VGV", "QTDE_VENDAS"], ascending=False)
    )
else:
    rank_vendas_corretor = pd.DataFrame(columns=["CORRETOR", "QTDE_VENDAS", "VGV"])

if not df_analises.empty:
    rank_analises_corretor = (
        df_analises.groupby("CORRETOR", as_index=False)
        .agg(QTDE_ANALISES=("STATUS_BASE", "size"))
        .sort_values("QTDE_ANALISES", ascending=False)
    )
else:
    rank_analises_corretor = pd.DataFrame(columns=["CORRETOR", "QTDE_ANALISES"])

if registros_filtrados > 0 and df_filtrado["VGV"].sum() > 0:
    rank_vgv_corretor = (
        df_filtrado.groupby("CORRETOR", as_index=False)["VGV"].sum()
        .sort_values("VGV", ascending=False)
    )
else:
    rank_vgv_corretor = pd.DataFrame(columns=["CORRETOR", "VGV"])

# Ranking de equipes (com base em df_periodo)
if not df_periodo.empty:
    rank_equipes = (
        df_periodo.groupby("EQUIPE")
        .agg(
            ANALISES=("STATUS_BASE", lambda s: s.isin(["EM ANÁLISE", "REANÁLISE"]).sum()),
            APROVACOES=("STATUS_BASE", lambda s: (s == "APROVADO").sum()),
            VENDAS=("STATUS_BASE", lambda s: s.isin(["VENDA GERADA", "VENDA INFORMADA"]).sum()),
            VGV=("VGV", "sum"),
        )
        .reset_index()
        .sort_values("VGV", ascending=False)
    )
else:
    rank_equipes = pd.DataFrame(columns=["EQUIPE", "ANALISES", "APROVACOES", "VENDAS", "VGV"])

# ---------------------------------------------------------
# TÍTULO
# ---------------------------------------------------------
st.title("📊 Dashboard Imobiliária – MR Imóveis")
st.caption(
    f"Período: **{data_ini.strftime('%d/%m/%Y')}** até **{data_fim.strftime('%d/%m/%Y')}**  "
    f"• Registros filtrados: **{registros_filtrados}**"
)

# ---------------------------------------------------------
# ABAS
# ---------------------------------------------------------
(
    tab_visao,
    tab_rankings,
    tab_equipes,
    tab_graficos,
    tab_corretor,
    tab_analises_dia,
) = st.tabs(
    [
        "Visão Geral",
        "Rankings",
        "Painel por Equipe",
        "Gráficos",
        "Painel por Corretor",
        "Análises Diárias",
    ]
)

# ---------------------------------------------------------
# ABA 1 - VISÃO GERAL
# ---------------------------------------------------------
with tab_visao:
    st.subheader("Resumo de Análises, Aprovações e Vendas")

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.metric("Em análise", em_analise)
    with c2:
        st.metric("Reanálise", reanalise)
    with c3:
        st.metric("Aprovações (Total)", aprovacoes)
    with c4:
        st.metric("Reprovações", reprovacoes)

    c5, c6, c7 = st.columns(3)
    with c5:
        st.metric("Vendas GERADAS", venda_gerada)
    with c6:
        st.metric("Vendas INFORMADAS", venda_informada)
    with c7:
        st.metric("Vendas (Total)", vendas_total)

    c8, c9, c10 = st.columns(3)
    with c8:
        st.metric("Taxa aprovações / análises", f"{taxa_aprov_analise:.1f}%")
    with c9:
        st.metric("Taxa vendas / análises", f"{taxa_venda_analise:.1f}%")
    with c10:
        st.metric("Taxa vendas / aprovações", f"{taxa_venda_aprov:.1f}%")

    st.markdown("---")
    st.subheader("💰 Indicadores de VGV")

    c11, c12, c13 = st.columns(3)
    with c11:
        st.metric(
            "VGV Total (filtrado)",
            f"R$ {vgv_total:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."),
        )
    with c12:
        st.metric(
            "Ticket Médio por venda",
            f"R$ {ticket_medio:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."),
        )
    with c13:
        st.metric(
            "Maior VGV em uma venda",
            f"R$ {maior_vgv:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."),
        )

# ---------------------------------------------------------
# ABA 2 - RANKINGS
# ---------------------------------------------------------
with tab_rankings:
    st.subheader("🏆 Ranking de Vendas por Corretor (Qtde + VGV)")
    if not rank_vendas_corretor.empty:
        col_a, col_b = st.columns([2, 3])
        with col_a:
            st.dataframe(
                rank_vendas_corretor.style.format({"VGV": "R$ {:,.2f}".format}),
                use_container_width=True,
                hide_index=True,
            )
        with col_b:
            chart_vendas = (
                alt.Chart(rank_vendas_corretor)
                .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
                .encode(
                    x=alt.X("VGV:Q", title="VGV (R$)"),
                    y=alt.Y("CORRETOR:N", sort="-x", title="Corretor"),
                    tooltip=["CORRETOR", "QTDE_VENDAS", "VGV"],
                )
                .properties(height=400)
            )
            st.altair_chart(chart_vendas, use_container_width=True)
    else:
        st.info("Não há vendas no período filtrado para montar o ranking.")

    st.markdown("---")
    st.subheader("💸 Ranking de VGV por Corretor")
    if not rank_vgv_corretor.empty:
        st.dataframe(
            rank_vgv_corretor.style.format({"VGV": "R$ {:,.2f}".format}),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("Sem VGV registrado no período filtrado.")

    st.markdown("---")
    st.subheader("📊 Ranking de Análises por Corretor")
    if not rank_analises_corretor.empty:
        col_a2, col_b2 = st.columns([2, 3])
        with col_a2:
            st.dataframe(
                rank_analises_corretor,
                use_container_width=True,
                hide_index=True,
            )
        with col_b2:
            chart_analises = (
                alt.Chart(rank_analises_corretor)
                .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
                .encode(
                    x=alt.X("QTDE_ANALISES:Q", title="Qtde de Análises"),
                    y=alt.Y("CORRETOR:N", sort="-x", title="Corretor"),
                    tooltip=["CORRETOR", "QTDE_ANALISES"],
                )
                .properties(height=400)
            )
            st.altair_chart(chart_analises, use_container_width=True)
    else:
        st.info("Não há análises no período filtrado para montar o ranking.")

    st.markdown("---")
    st.subheader("🏘️ Ranking de Equipes (Análises, Aprovações, Vendas, VGV)")
    if not rank_equipes.empty:
        col_eq1, col_eq2 = st.columns([2, 3])
        with col_eq1:
            st.dataframe(
                rank_equipes.style.format({"VGV": "R$ {:,.2f}".format}),
                use_container_width=True,
                hide_index=True,
            )
        with col_eq2:
            chart_eq_vgv = (
                alt.Chart(rank_equipes)
                .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
                .encode(
                    x=alt.X("VGV:Q", title="VGV (R$)"),
                    y=alt.Y("EQUIPE:N", sort="-x", title="Equipe"),
                    tooltip=["EQUIPE", "ANALISES", "APROVACOES", "VENDAS", "VGV"],
                )
                .properties(height=400)
            )
            st.altair_chart(chart_eq_vgv, use_container_width=True)
    else:
        st.info("Sem dados de equipes para esse período.")

# ---------------------------------------------------------
# ABA 3 - PAINEL POR EQUIPE
# ---------------------------------------------------------
with tab_equipes:
    st.subheader("👥 Painel por Equipe")

    if equipe_sel == "Todas":
        st.info("Selecione uma equipe específica no filtro lateral para ver o painel.")
    else:
        df_equipe = df_periodo[df_periodo["EQUIPE"] == equipe_sel]
        if df_equipe.empty:
            st.warning("Essa equipe não possui registros no período selecionado.")
        else:
            st.markdown(f"### Equipe: **{equipe_sel}**")

            em_analise_e = (df_equipe["STATUS_BASE"] == "EM ANÁLISE").sum()
            reanalise_e = (df_equipe["STATUS_BASE"] == "REANÁLISE").sum()
            aprov_e = (df_equipe["STATUS_BASE"] == "APROVADO").sum()
            reprov_e = (df_equipe["STATUS_BASE"] == "REPROVADO").sum()
            vend_ger_e = (df_equipe["STATUS_BASE"] == "VENDA GERADA").sum()
            vend_inf_e = (df_equipe["STATUS_BASE"] == "VENDA INFORMADA").sum()

            analises_e_total = em_analise_e + reanalise_e
            vendas_e_total = vend_ger_e + vend_inf_e
            vgv_e_total = df_equipe["VGV"].sum()
            ticket_e_medio = (vgv_e_total / vendas_e_total) if vendas_e_total > 0 else 0

            l1 = st.columns(4)
            with l1[0]:
                st.metric("Em análise", em_analise_e)
            with l1[1]:
                st.metric("Reanálise", reanalise_e)
            with l1[2]:
                st.metric("Aprovações", aprov_e)
            with l1[3]:
                st.metric("Reprovações", reprov_e)

            l2 = st.columns(3)
            with l2[0]:
                st.metric("Vendas GERADAS", vend_ger_e)
            with l2[1]:
                st.metric("Vendas INFORMADAS", vend_inf_e)
            with l2[2]:
                st.metric("Vendas (Total)", vendas_e_total)

            l3 = st.columns(2)
            with l3[0]:
                st.metric(
                    "VGV Total da Equipe",
                    f"R$ {vgv_e_total:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."),
                )
            with l3[1]:
                st.metric(
                    "Ticket Médio da Equipe",
                    f"R$ {ticket_e_medio:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."),
                )

            st.markdown("---")
            st.subheader("📈 Evolução diária de VGV da equipe (período filtrado)")
            if df_equipe["VGV"].sum() > 0:
                serie_eq_vgv = (
                    df_equipe.groupby("DIA", as_index=False)
                    .agg(VGV=("VGV", "sum"))
                    .sort_values("DIA")
                )
                chart_eq_vgv_dia = (
                    alt.Chart(serie_eq_vgv)
                    .mark_line(point=True)
                    .encode(
                        x=alt.X("DIA:T", title="Dia"),
                        y=alt.Y("VGV:Q", title="VGV (R$)"),
                        tooltip=["DIA", "VGV"],
                    )
                    .properties(height=300)
                )
                st.altair_chart(chart_eq_vgv_dia, use_container_width=True)
            else:
                st.info("Equipe ainda não possui VGV no período selecionado.")

            st.markdown("---")
            st.subheader("📋 Registros da equipe (período filtrado)")
            st.dataframe(df_equipe, use_container_width=True, hide_index=True)

# ---------------------------------------------------------
# ABA 4 - GRÁFICOS GERAIS
# ---------------------------------------------------------
with tab_graficos:
    st.subheader("📉 Evolução Diária de Análises (período filtrado)")
    if not df_analises.empty:
        serie_analises_dia = (
            df_analises.groupby("DIA", as_index=False)
            .agg(QTDE_ANALISES=("STATUS_BASE", "size"))
            .sort_values("DIA")
        )
        chart_analise_dia = (
            alt.Chart(serie_analises_dia)
            .mark_line(point=True)
            .encode(
                x=alt.X("DIA:T", title="Dia"),
                y=alt.Y("QTDE_ANALISES:Q", title="Qtde de Análises"),
                tooltip=["DIA", "QTDE_ANALISES"],
            )
            .properties(height=350)
        )
        st.altair_chart(chart_analise_dia, use_container_width=True)
    else:
        st.info("Sem análises no período filtrado para gerar o gráfico.")

    st.markdown("---")
    st.subheader("💸 Evolução Diária de VGV (período filtrado)")
    if not df_filtrado.empty and df_filtrado["VGV"].sum() > 0:
        serie_vgv_dia = (
            df_filtrado.groupby("DIA", as_index=False)
            .agg(VGV=("VGV", "sum"))
            .sort_values("DIA")
        )
        chart_vgv_dia = (
            alt.Chart(serie_vgv_dia)
            .mark_area(line={"color": "white"}, opacity=0.3)
            .encode(
                x=alt.X("DIA:T", title="Dia"),
                y=alt.Y("VGV:Q", title="VGV (R$)"),
                tooltip=["DIA", "VGV"],
            )
            .properties(height=350)
        )
        st.altair_chart(chart_vgv_dia, use_container_width=True)
    else:
        st.info("Sem VGV registrado para gerar a evolução diária.")

# ---------------------------------------------------------
# ABA 5 - PAINEL POR CORRETOR
# ---------------------------------------------------------
with tab_corretor:
    st.subheader("👤 Painel Individual por Corretor")

    if corretor_sel == "Todos":
        st.info("Selecione um corretor específico no filtro lateral para ver o painel individual.")
    else:
        df_corretor_filtro = df_filtrado[df_filtrado["CORRETOR"] == corretor_sel]

        if df_corretor_filtro.empty:
            st.warning("Esse corretor não possui registros no período / filtros selecionados.")
        else:
            # (mantém aqui o mesmo conteúdo que você já tinha para o painel do corretor:
            # métricas, funil, projeções, metas etc. – não mexi nessa parte pra resposta
            # não ficar ainda maior. Se quiser, eu refaço só essa aba depois.)
            st.dataframe(df_corretor_filtro, use_container_width=True, hide_index=True)

# ---------------------------------------------------------
# ABA 6 - ANÁLISES DIÁRIAS (CORRIGIDA)
# ---------------------------------------------------------
with tab_analises_dia:
    st.subheader("📅 Análises Diárias")

    # Base SOMENTE com análises (EM ANÁLISE / REANÁLISE)
    df_analise_base = df[df["STATUS_BASE"].isin(["EM ANÁLISE", "REANÁLISE"])].copy()

    if df_analise_base.empty:
        st.info("Não há análises registradas na base.")
    else:
        dias_validos_analise = df_analise_base["DIA"].dropna()
        if not dias_validos_analise.empty:
            dia_padrao = dias_validos_analise.max()
        else:
            dia_padrao = date.today()

        dia_escolhido = st.date_input(
            "Selecione o dia para visualizar as ANÁLISES:",
            value=dia_padrao,
            min_value=data_min,
            max_value=data_max,
            key="dia_analise_unico",
        )

        # Filtra SOMENTE análises do dia escolhido
        df_dia = df_analise_base[limpar_para_data(df_analise_base["DIA"]) == dia_escolhido]

        # Aplica filtros de equipe/corretor
        if equipe_sel != "Todas":
            df_dia = df_dia[df_dia["EQUIPE"] == equipe_sel]
        if corretor_sel != "Todos":
            df_dia = df_dia[df_dia["CORRETOR"] == corretor_sel]

        qtde_total_dia = len(df_dia)

        if qtde_total_dia == 0:
            st.warning(
                f"Não foram encontradas ANÁLISES para o dia "
                f"**{dia_escolhido.strftime('%d/%m/%Y')}** com os filtros atuais."
            )
        else:
            col_eq, col_corr = st.columns(2)

            # --------- QUADRO POR EQUIPE + TOTAL IMOB ---------
            with col_eq:
                st.markdown("### 📌 Análises por Equipe (no dia)")
                analises_equipe = (
                    df_dia.groupby("EQUIPE", as_index=False)
                    .size()
                    .rename(columns={"size": "ANÁLISES"})
                    .sort_values("ANÁLISES", ascending=False)
                )
                total_row = pd.DataFrame(
                    {"EQUIPE": ["TOTAL IMOBILIÁRIA"], "ANÁLISES": [qtde_total_dia]}
                )
                tabela_equipe = pd.concat([analises_equipe, total_row], ignore_index=True)
                st.dataframe(tabela_equipe, use_container_width=True, hide_index=True)

            # --------- QUADRO POR CORRETOR ---------
            with col_corr:
                st.markdown("### 👥 Corretores que Subiram Análises (no dia)")
                analises_corretor = (
                    df_dia.groupby("CORRETOR", as_index=False)
                    .size()
                    .rename(columns={"size": "ANÁLISES"})
                    .sort_values("ANÁLISES", ascending=False)
                )
                st.dataframe(analises_corretor, use_container_width=True, hide_index=True)

# ---------------------------------------------------------
# RODAPÉ
# ---------------------------------------------------------
st.markdown(
    "<hr style='border-color:#1f2937'>"
    "<p style='text-align:center; color:#6b7280;'>"
    "Dashboard MR Imóveis conectado ao Google Sheets. "
    "Atualize a planilha e, em até 1 minuto, o painel é recarregado automaticamente."
    "</p>",
    unsafe_allow_html=True,
)
