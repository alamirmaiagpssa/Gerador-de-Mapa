import streamlit as st
import pandas as pd
import geobr
from unidecode import unidecode
import plotly.express as px
import plotly.graph_objects as go

st.set_page_config(page_title="Gerador de Mapas PRO", layout="wide")


# ==========================================
# CACHE DE DADOS
# ==========================================
@st.cache_data(show_spinner=False)
def carregar_malha(uf):
    df = geobr.read_municipality(code_muni=uf, year=2020)
    df['muni_norm'] = df['name_muni'].apply(lambda x: unidecode(str(x)).upper().strip())
    df = df.to_crs(epsg=4326)
    centroides = df.to_crs(epsg=3857).centroid.to_crs(epsg=4326)
    df['centro_lat'] = centroides.y
    df['centro_lon'] = centroides.x
    return df


# ==========================================
# INTERFACE DO USUÁRIO
# ==========================================
st.title("🗺️ Gerador de Mapas PRO")
st.write("Versão Final: Fundo limpo, cores sólidas e textos perfeitamente ajustáveis.")

col1, col2, col3 = st.columns([1, 2, 1])
with col1:
    sigla_uf = st.text_input("Estado (Sigla):", max_chars=2, placeholder="Ex: PB, MG").strip().upper()
with col2:
    cidades_input = st.text_input("Cidades (separadas por vírgula):", placeholder="Ex: João Pessoa, Cabedelo")
with col3:
    # A MÁGICA 1: Nova opção de fundo sem os nomes originais!
    opcoes_fundo = ["Fundo Limpo (Sem Nomes)", "carto-positron", "open-street-map", "carto-darkmatter"]
    estilo_selecionado = st.selectbox("Estilo do Fundo:", opcoes_fundo)

centro_lat, centro_lon = -14.235, -51.925
zoom_inicial = 3
dados_mapa = None
cidades_destaque = pd.DataFrame()

# ==========================================
# LÓGICA DE TEMPO REAL
# ==========================================
if len(sigla_uf) == 2:
    with st.spinner(f'Carregando mapa...'):
        try:
            dados_mapa = carregar_malha(sigla_uf).copy()
            minx, miny, maxx, maxy = dados_mapa.total_bounds
            centro_lat, centro_lon = (miny + maxy) / 2, (minx + maxx) / 2
            zoom_inicial = 6
            dados_mapa['Cor'] = 'Outras Cidades'
        except Exception:
            st.error(f"Erro ao carregar o estado {sigla_uf}.")
            dados_mapa = None

if dados_mapa is not None and cidades_input:
    lista_cidades = [c.strip() for c in cidades_input.split(',') if c.strip()]

    st.markdown("### 🎛️ Painel de Controle dos Nomes")

    df_edit = pd.DataFrame({
        'Cidade (Busca)': lista_cidades,
        'Texto no Mapa': lista_cidades,
        'Tamanho': [14] * len(lista_cidades),
        'Desloc. X (Esq/Dir)': [0.0] * len(lista_cidades),
        'Desloc. Y (Baixo/Cima)': [0.0] * len(lista_cidades)
    })

    df_final = st.data_editor(df_edit, hide_index=True, use_container_width=True)
    df_final['localidade_norm'] = df_final['Cidade (Busca)'].apply(lambda x: unidecode(str(x)).upper().strip())

    for idx, row in df_final.iterrows():
        dados_mapa.loc[dados_mapa['muni_norm'] == row['localidade_norm'], 'Cor'] = 'Cidade Alvo'

    cidades_destaque = dados_mapa[dados_mapa['Cor'] == 'Cidade Alvo'].merge(
        df_final, how='inner', left_on='muni_norm', right_on='localidade_norm'
    )

    if not cidades_destaque.empty:
        minx, miny, maxx, maxy = cidades_destaque.total_bounds
        centro_lat, centro_lon = (miny + maxy) / 2, (minx + maxx) / 2
        zoom_inicial = 9

# ==========================================
# RENDERIZAÇÃO DO MAPA
# ==========================================
# Define qual estilo de mapa o Plotly vai usar na base
if estilo_selecionado == "Fundo Limpo (Sem Nomes)":
    estilo_plot = "white-bg"  # Base branca para injetarmos o mapa customizado
else:
    estilo_plot = estilo_selecionado

if dados_mapa is None:
    fig = px.scatter_mapbox(lat=[-14.235], lon=[-51.925], zoom=3, mapbox_style=estilo_plot)
else:
    fig = px.choropleth_mapbox(
        dados_mapa,
        geojson=dados_mapa.geometry,
        locations=dados_mapa.index,
        color='Cor',
        # A MÁGICA 2: A cidade alvo recebe cor 100% sólida. O resto recebe cor com 20% de transparência (0.2).
        color_discrete_map={'Outras Cidades': 'rgba(189, 195, 199, 0.2)', 'Cidade Alvo': 'rgba(52, 152, 219, 1.0)'},
        hover_name='name_muni',
        hover_data={'Cor': False},
        mapbox_style=estilo_plot,
        center={"lat": centro_lat, "lon": centro_lon},
        zoom=zoom_inicial,
        opacity=1.0  # Opacidade no máximo para que a cor sólida funcione!
    )

# ==========================================
# AJUSTES DE FUNDO E HOVER
# ==========================================
# Se o usuário escolheu o fundo limpo, nós injetamos os blocos do CartoDB sem rótulos
if estilo_selecionado == "Fundo Limpo (Sem Nomes)":
    fig.update_layout(
        mapbox_layers=[{
            "below": 'traces',
            "sourcetype": "raster",
            "sourceattribution": "CartoDB",
            "source": ["https://a.basemaps.cartocdn.com/light_nolabels/{z}/{x}/{y}@2x.png"]
        }]
    )

fig.update_layout(margin={"r": 0, "t": 0, "l": 0, "b": 0}, showlegend=False)

# A MÁGICA 3: Limpa a caixinha preta do hover para mostrar SÓ o nome da cidade, sem o "index=174"
fig.update_traces(
    hovertemplate='<b>%{hovertext}</b><extra></extra>',
    marker_line_width=1,
    marker_line_color='#7F8C8D',
    selector=dict(type='choroplethmapbox')
)

# ==========================================
# INJEÇÃO DOS TEXTOS
# ==========================================
if not cidades_destaque.empty:
    for idx, row in cidades_destaque.iterrows():
        lat_ajustada = row['centro_lat'] + (row['Desloc. Y (Baixo/Cima)'] * 0.01)
        lon_ajustada = row['centro_lon'] + (row['Desloc. X (Esq/Dir)'] * 0.01)

        fig.add_trace(go.Scattermapbox(
            lat=[lat_ajustada],
            lon=[lon_ajustada],
            mode='text',
            text=[str(row['Texto no Mapa'])],
            textfont=dict(
                size=int(row['Tamanho']),
                color='#0A2F51'
            ),
            hoverinfo='skip',
            showlegend=False
        ))

st.plotly_chart(fig, use_container_width=True)