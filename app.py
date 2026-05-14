import streamlit as st
import pandas as pd
import requests
import base64
import json
import time
import yaml
import os
import re
import unicodedata
import math
import datetime
import random
import io
from yaml.loader import SafeLoader
import streamlit_authenticator as stauth
from concurrent.futures import ThreadPoolExecutor, as_completed
from bs4 import BeautifulSoup
import urllib.parse

# ============================================================
# 1. SISTEMA DE SEGURANÇA E USUÁRIOS
# ============================================================
DB_FILE = 'usuarios.yaml'

if not os.path.exists(DB_FILE):
    with open(DB_FILE, 'w') as file:
        yaml.dump({
            'credentials': {'usernames': {}},
            'cookie': {'expiry_days': 0, 'key': 'vtex_secure_2026', 'name': 'vtex_auth_cookie'},
            'pre_authorized': None
        }, file)

with open(DB_FILE) as file:
    config = yaml.load(file, Loader=SafeLoader)

st.set_page_config(
    page_title="VTEX — Automações",
    page_icon="🛒",
    layout="centered",
    initial_sidebar_state="expanded",
)

authenticator = stauth.Authenticate(
    config['credentials'],
    config['cookie']['name'],
    config['cookie']['key'],
    cookie_expiry_days=0.0416,
    pre_authorized=None,
    auto_hash=True
)

# ============================================================
# 2. INTERFACE DE ACESSO (LOGIN/CADASTRO)
# ============================================================
authenticator.login(location='main')

if st.session_state["authentication_status"] is False:
    st.error('Usuário ou senha incorretos.')

elif st.session_state["authentication_status"] is None:
    st.markdown("<h1 style='text-align:center; color:#58a6ff; font-family:Sora;'>VTEX Tool</h1>", unsafe_allow_html=True)
    with st.expander("📝 Ainda não tem acesso? Cadastre-se"):
        try:
            email_reg, user_reg, name_reg = authenticator.register_user(location='main')
            if email_reg:
                with open(DB_FILE, 'w') as file:
                    yaml.dump(config, file, default_flow_style=False)
                st.success('Cadastro realizado! Faça o login acima.')
        except Exception as e:
            st.error(f"Erro no cadastro: {e}")

# ============================================================
# 3. ÁREA LOGADA
# ============================================================
elif st.session_state["authentication_status"]:

    # CSS
    st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;600&family=Sora:wght@300;400;600;700&display=swap');
    :root {
        --bg: #0d1117; --card: #161b22; --border: #30363d;
        --text: #e6edf3; --subtext: #8b949e; --title: #58a6ff; --verde: #2ea043;
    }
    html, body, [data-testid="stAppViewContainer"] {
        background-color: var(--bg) !important;
        color: var(--text) !important;
        font-family: 'Sora', sans-serif !important;
    }
    [data-testid="stSidebar"] { background: var(--card) !important; }
    h1, h2, h3 { font-family: 'Sora', sans-serif !important; color: var(--title) !important; }
    #MainMenu { visibility: hidden; }
    footer { visibility: hidden; }
    header { background: transparent !important; }
    input[type="text"], input[type="password"] {
        background-color: var(--card) !important;
        color: var(--text) !important;
        border: 1px solid var(--border) !important;
        border-radius: 6px !important;
    }
    .stButton > button {
        font-family: 'Sora', sans-serif !important;
        font-weight: 600 !important;
        border-radius: 6px !important;
    }
    .stProgress > div > div { background-color: var(--verde) !important; }
    </style>
    """, unsafe_allow_html=True)

    # SIDEBAR
    with st.sidebar:
        st.markdown(f"## Olá, {st.session_state['name']}!")
        authenticator.logout('🚪 Sair da Conta', 'sidebar')
        st.divider()

        # Menu de navegação entre automações
        st.markdown("### 🛠️ Automações")
        automacao = st.radio(
            "Selecione:",
            ["🏷️ Políticas de Venda", "📦 Combo Creator", "🔗 Compre Junto"],
            key="automacao_selecionada"
        )
        st.divider()
        st.caption("A sessão expira em 60 min de inatividade.")

    # ============================================================
    # AUTOMAÇÃO 1 — POLÍTICAS DE VENDA
    # ============================================================
    if automacao == "🏷️ Políticas de Venda":

        st.markdown("""
        <div style="text-align:center; padding: 20px 0;">
            <span style="font-size:2.5rem; font-weight:700; color:#58a6ff;">VTEX</span><br>
            <span style="color:#8b949e;">Gerenciador de Políticas de Venda</span>
        </div><hr>
        """, unsafe_allow_html=True)

        # --- Funções Políticas ---
        def descobrir_account(cookie: str) -> str:
            try:
                raw = cookie.strip()
                if raw.startswith("VtexIdclientAutCookie="):
                    raw = raw[len("VtexIdclientAutCookie="):]
                payload = raw.split(".")[1]
                payload += "=" * (-len(payload) % 4)
                return json.loads(base64.urlsafe_b64decode(payload))["account"]
            except:
                return ""

        def limpar(valor):
            return str(valor).strip().lower() if not pd.isna(valor) else ""

        def tratar_lista(valor):
            valor = str(valor).replace(".0", "").strip()
            if not valor:
                return []
            return list(dict.fromkeys([int(float(x.strip())) for x in valor.split(",") if x.strip()]))

        def criar_sessao_pol(cookie: str) -> requests.Session:
            s = requests.Session()
            token = cookie.replace("VtexIdclientAutCookie=", "")
            s.headers.update({
                "Cookie": f"VtexIdclientAutCookie={token}",
                "Content-Type": "application/json",
                "User-Agent": "Mozilla/5.0"
            })
            return s

        def parse_planilha(uploaded_file):
            try:
                df = pd.read_excel(uploaded_file, dtype=str)
                df.columns = df.columns.str.strip().str.lower()
                produtos = []
                for _, row in df.iterrows():
                    pid_raw = str(row.get("id_product", "")).replace(".0", "").strip()
                    if not pid_raw:
                        continue
                    pid = str(int(float(pid_raw)))
                    rem_val = limpar(row.get("políticas para remover", ""))
                    produtos.append({
                        "product_id": pid,
                        "remover_todas": rem_val == "todas",
                        "remover": tratar_lista(rem_val) if rem_val != "todas" else [],
                        "adicionar": tratar_lista(row.get("políticas para adicionar", ""))
                    })
                return produtos, ""
            except Exception as e:
                return [], str(e)

        def processar_produto(item, account, session):
            pid = item["product_id"]
            try:
                url_base = f"https://{account}.myvtex.com/api/catalog/pvt/product/{pid}/salespolicy"
                r_get = session.get(url_base, timeout=15)
                atuais = [p["StoreId"] for p in r_get.json()]
                logs = []
                rem = atuais if item["remover_todas"] else [p for p in item["remover"] if p in atuais]
                for p in rem:
                    session.delete(f"{url_base}/{p}", timeout=15)
                    logs.append(f"🗑 Removida {p}")
                for p in item["adicionar"]:
                    session.post(f"{url_base}/{p}", timeout=15)
                    logs.append(f"✅ Adicionada {p}")
                return pid, logs or ["⚠️ Sem alteração"], True
            except Exception as e:
                return pid, [f"❌ Erro: {e}"], False

        # Navegação interna — Políticas
        if "pol_step" not in st.session_state:
            st.session_state.pol_step = "login_vtex"

        if st.session_state.pol_step == "login_vtex":
            st.markdown("### 🔐 Passo 1: Autenticação VTEX")
            ck_in = st.text_input("VtexIdclientAutCookie:", type="password", key="pol_cookie")
            if st.button("Validar Acesso →", type="primary", use_container_width=True, key="pol_btn_login"):
                acc = descobrir_account(ck_in)
                if acc:
                    st.session_state.pol_account = acc
                    st.session_state.pol_session = criar_sessao_pol(ck_in)
                    st.session_state.pol_step = "planilha"
                    st.rerun()
                else:
                    st.error("Cookie inválido.")

        elif st.session_state.pol_step == "planilha":
            st.success(f"Conectado à conta: {st.session_state.pol_account}")
            up = st.file_uploader("Upload da Planilha Excel", type=["xlsx"], key="pol_upload")
            if up and st.button("Ler Planilha →", type="primary", use_container_width=True, key="pol_btn_planilha"):
                prods, err = parse_planilha(up)
                if not err:
                    st.session_state.pol_produtos = prods
                    st.session_state.pol_step = "execucao"
                    st.rerun()
                else:
                    st.error(err)

        elif st.session_state.pol_step == "execucao":
            st.markdown(f"### 🚀 Processando {len(st.session_state.pol_produtos)} produtos")
            if st.button("Iniciar Automação", type="primary", use_container_width=True, key="pol_btn_exec"):
                pb = st.progress(0)
                la = st.empty()
                res_logs = []
                with ThreadPoolExecutor(max_workers=8) as exe:
                    futures = {
                        exe.submit(processar_produto, p, st.session_state.pol_account, st.session_state.pol_session): p
                        for p in st.session_state.pol_produtos
                    }
                    for i, f in enumerate(as_completed(futures)):
                        pid, logs, _ = f.result()
                        res_logs.append(f"ID {pid}: {', '.join(logs)}")
                        la.code("\n".join(res_logs[-10:]))
                        pb.progress((i + 1) / len(st.session_state.pol_produtos))
                st.success("Concluído!")

            if st.button("🏠 Voltar ao Início", key="pol_btn_voltar"):
                st.session_state.pol_step = "login_vtex"
                st.rerun()

    # ============================================================
    # AUTOMAÇÃO 2 — COMBO CREATOR
    # ============================================================
    elif automacao == "📦 Combo Creator":

        st.markdown("""
        <div style="text-align:center; padding: 20px 0;">
            <span style="font-size:2.5rem; font-weight:700; color:#58a6ff;">VTEX</span><br>
            <span style="color:#8b949e;">Combo Creator — Multi-Account</span>
        </div><hr>
        """, unsafe_allow_html=True)

        # ── Constantes Combo ──
        BRSHOP_ACCOUNT  = "samsungbrshop"
        EPP_ACCOUNT     = "samsungbrepp2"
        B2B_ACCOUNT     = "samsungbrb2b"
        SELLERS_EPP     = ["eppresidencial", "eppmembers"]
        SELLERS_B2B     = ["samsungbrshop"]
        BRAND_ID_BRSHOP = 2000001
        BRAND_ID_EPP    = 2000001
        BRAND_ID_B2B    = 9280
        POLITICAS       = {BRSHOP_ACCOUNT: 24, EPP_ACCOUNT: 10, B2B_ACCOUNT: 1}

        SPEC_BRAND        = "Samsung"
        SPEC_CONDITION    = "Novo"
        SPEC_SHIPPING     = "me1"
        SPEC_MANUFACTURER = "Samsung Eletronics Co Ltd"

        COL_REF_COMBO      = "SKU Kit Samsung"
        COL_NOME_COMBO     = "Descrição do Kit"
        COL_REF_COMPONENTE = "SKU's Componentes"
        COL_QTD            = "Qtd. Componentes"
        COL_PRECO          = "RRP (Preço DE) Componentes"
        COL_EAN            = "EAN"
        COL_BULLETS        = "Bullet Points Kit"
        COL_CATEGORIA      = "Categoria (selecionar)"

        _URL_IMAGEM_FIXA_FALLBACK = (
            "https://samsungbrshop.vteximg.com.br/arquivos/ids/281276/"
            "ADE8BE7B4FF4920207829616CC893C7E_961484e0-cae0-4ae2-be6b-d7f58eff9a4d_"
            "D5A62911B4964AB0C2F8F9D7F6F0C689_181a2231-f1b9-46c0-b27c-c0935b2d71fa_"
            "img-combos.jpg?v=639101344771300000"
        )

        # ── Utilitários ──
        def _vazio(v):
            if v is None: return True
            if isinstance(v, float) and math.isnan(v): return True
            return str(v).strip() == ""

        def _normalizar(txt):
            txt = str(txt).lower().strip()
            txt = unicodedata.normalize("NFKD", txt).encode("ascii", "ignore").decode()
            txt = re.sub(r"[^a-z0-9\s/.-]", "", txt)
            return re.sub(r"\s+", " ", txt).strip()

        def _tratar_preco(v):
            if _vazio(v): return None
            if isinstance(v, (int, float)): return float(v)
            s = str(v).strip().replace(".", "").replace(",", ".")
            try: return float(s)
            except: return None

        def _limpar_ean(ean):
            if _vazio(ean): return None
            if isinstance(ean, (int, float)): return str(int(ean))
            ean = str(ean).strip()
            if "." in ean: ean = ean.split(".")[0]
            ean = re.sub(r"\D", "", ean)
            return ean if ean else None

        def _gerar_link(nome, title_case=False):
            # SEMPRE minúsculo com hífen entre palavras
            # S25+  → s25-plus  |  " + " separador de combo → hífen
            texto = nome.strip()
            # '+' isolado (separador de combo) → espaço
            texto = re.sub(r'\s\+\s', ' ', texto)
            # '+' colado ao modelo → ' plus'
            texto = re.sub(r'(?<=[A-Za-z0-9])\+(?=\s|$)', ' plus', texto)
            texto = re.sub(r'(?<=[A-Za-z0-9])\+(?=[A-Za-z0-9])', ' plus ', texto)
            # Remove acentos
            texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("utf-8")
            # Minúsculo, remove inválidos, espaços → hífen
            texto = texto.lower()
            texto = re.sub(r'[^a-z0-9\s]', '', texto)
            texto = re.sub(r'\s+', '-', texto.strip())
            return re.sub(r'-+', '-', texto).strip('-')[:150]

        def _truncar_titulo(titulo, max_chars=60):
            if len(titulo) <= max_chars: return titulo
            trunc = titulo[:max_chars]
            idx = trunc.rfind(' ')
            return trunc[:idx].strip() if idx > max_chars // 2 else trunc.strip()

        def _gerar_bullets_html(texto):
            if _vazio(texto): return ""
            resultado = ""
            for linha in str(texto).split("\n"):
                linha = linha.replace("•", "").strip()
                if linha:
                    resultado += f"<br>{linha}</br>"
            return resultado

        def _normalizar_cookie(cookie):
            cookie = cookie.strip()
            if cookie.startswith("eyJ") and "=" not in cookie[:20]:
                cookie = f"VtexIdclientAutCookie={cookie}"
            return cookie

        def _criar_sessao(cookie):
            s = requests.Session()
            s.headers.update({
                "Cookie": cookie, "User-Agent": "Mozilla/5.0",
                "Accept": "application/json, text/html, */*",
            })
            return s

        def _testar_login(session, account):
            r = session.get(f"https://{account}.myvtex.com/api/catalog/pvt/product/1", timeout=10)
            return r.status_code != 401

        # ── Funções de pricing ──
        def _corrigir_preco_combo(session, account, sku, preco_total, log):
            url = f"https://{account}.vtexcommercestable.com.br/api/pricing/prices/{sku}"
            hdrs = {"Content-Type": "application/json", "Accept": "application/json"}
            session.put(url, headers=hdrs, json={
                "costPrice": preco_total, "listPrice": preco_total,
                "markup": 0, "fixedPrices": []
            })
            time.sleep(1)
            r = session.put(url, headers=hdrs, json={
                "costPrice": preco_total, "listPrice": preco_total,
                "markup": 0,
                "fixedPrices": [{"tradePolicyId": "1", "value": preco_total, "minQuantity": 1}]
            })
            if r.status_code in (200, 201):
                log(f"💰 Preço: R$ {preco_total:.2f} (base + lista + fixo)")
            else:
                log(f"⚠️ Erro pricing: {r.status_code}")

        # ── Funções de produto ──
        def _buscar_sku_por_refid(session, account, refid):
            if _vazio(refid): return None
            r = session.get(
                f"https://{account}.myvtex.com/api/catalog/pvt/stockkeepingunit",
                params={"refId": str(refid).strip()}, timeout=15
            )
            if r.status_code != 200 or not r.text.strip(): return None
            try:
                data = r.json()
                if isinstance(data, list) and data: return data[0].get("Id")
                if isinstance(data, dict): return data.get("Id")
            except: pass
            r2 = session.get(
                f"https://{account}.vtexcommercestable.com.br/api/catalog_system/pvt/sku/stockkeepingunitidbyrefid/{refid}",
                timeout=15
            )
            if r2.status_code == 200:
                try: return int(r2.text.strip().strip('"'))
                except: pass
            return None

        def _pegar_produto_id(session, account, sku_id):
            r = session.get(
                f"https://{account}.myvtex.com/api/catalog/pvt/stockkeepingunit/{sku_id}",
                timeout=15
            )
            if r.status_code == 200:
                try: return r.json().get("ProductId")
                except: pass
            return None

        def _adicionar_ean(session, account, sku_id, ean, log):
            ean = _limpar_ean(ean)
            if not sku_id or not ean: return
            r = session.post(
                f"https://{account}.myvtex.com/api/catalog/pvt/stockkeepingunit/{sku_id}/ean/{ean}",
                timeout=15
            )
            if r.status_code not in (200, 201):
                log(f"⚠️ Erro EAN: {r.status_code}")

        def _inserir_politica(session, account, product_id, log):
            pol = POLITICAS.get(account)
            if not pol: return
            r = session.post(
                f"https://{account}.myvtex.com/api/catalog/pvt/product/{product_id}/salespolicy/{pol}",
                timeout=15
            )
            if r.status_code in (200, 201, 204):
                log(f"🏷️ Política {pol} inserida")
            elif r.status_code == 409:
                log(f"ℹ️ Já na política {pol}")

        def _virar_kit(session, account, sku_id):
            r = session.get(
                f"https://{account}.myvtex.com/api/catalog/pvt/stockkeepingunit/{sku_id}",
                timeout=15
            )
            if r.status_code != 200: return
            data = r.json()
            if not data.get("IsKit"):
                data["IsKit"] = True
                session.put(
                    f"https://{account}.myvtex.com/api/catalog/pvt/stockkeepingunit/{sku_id}",
                    json=data, timeout=15
                )

        def _adicionar_sku_kit(session, account, sku_kit, sku_add, qtd, log):
            r = session.post(
                f"https://{account}.myvtex.com/api/catalog/pvt/stockkeepingunitkit",
                json={"StockKeepingUnitParent": int(sku_kit), "StockKeepingUnitId": int(sku_add), "Quantity": max(1, int(qtd))},
                timeout=15
            )
            if r.status_code not in (200, 201):
                txt = (r.text or "").lower()
                if not any(x in txt for x in ["already", "existe", "duplicate"]):
                    log(f"⚠️ Erro kit {sku_add}: {r.status_code}")

        def _extrair_form(html):
            soup = BeautifulSoup(html, "html.parser")
            return {i.get("name"): i.get("value", "") for i in soup.find_all("input") if i.get("name")}

        def _atualizar_preco_componente(session, account, sku_kit, produto_id, sku_add, preco, log):
            if preco is None: return
            url = f"https://{account}.vtexcommercestable.com.br/admin/Site/SkuKit.aspx?IdProduto={produto_id}&IdSku={sku_kit}"
            hdrs = {"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}
            r = session.get(url, headers=hdrs, timeout=15)
            if r.status_code != 200: return
            soup = BeautifulSoup(r.text, "html.parser")
            for tag in soup.find_all("a"):
                href = tag.get("href", "")
                if "__doPostBack" not in href: continue
                linha = tag.find_parent("tr")
                if not linha or str(sku_add) not in linha.text: continue
                match = re.search(r"__doPostBack\('([^']+)'", href)
                if not match: continue
                form = _extrair_form(r.text)
                form["__EVENTTARGET"] = match.group(1)
                form["__EVENTARGUMENT"] = ""
                r2 = session.post(url, data=form, headers=hdrs, allow_redirects=True, timeout=15)
                id_filho_match = re.search(r"IdSkuKitFilho=(\d+)", urllib.parse.unquote(r2.url))
                if not id_filho_match: return
                id_filho = id_filho_match.group(1)
                url2 = (f"https://{account}.vtexcommercestable.com.br/admin/Site/SkuKitForm.aspx"
                        f"?IdProduto={produto_id}&IdSku={sku_kit}&IdSkuKitFilho={id_filho}")
                r3 = session.get(url2, headers=hdrs, timeout=15)
                if r3.status_code != 200: return
                form2 = _extrair_form(r3.text)
                preco_txt = f"{preco:.2f}".replace(".", ",")
                alterou = False
                for k in form2:
                    if "preco" in k.lower():
                        form2[k] = preco_txt
                        alterou = True
                if not alterou: return
                form2["ctl00$Conteudo$Tabs$pnlSkuServico$BtnSalvar"] = "Salvar"
                session.post(url2, data=form2, headers=hdrs, timeout=15)
                log(f"💲 Preço componente {sku_add}: R$ {preco:.2f}")
                return

        def _atualizar_bullets(session, account, produto_id, bullets, log):
            r = session.get(
                f"https://{account}.myvtex.com/api/catalog/pvt/product/{produto_id}",
                timeout=15
            )
            if r.status_code != 200: return
            data = r.json()
            data["DescriptionShort"] = bullets
            session.put(
                f"https://{account}.myvtex.com/api/catalog/pvt/product/{produto_id}",
                json=data, timeout=15
            )

        def _buscar_link_produto(session, account, produto_id):
            r = session.get(
                f"https://{account}.myvtex.com/api/catalog/pvt/product/{produto_id}",
                timeout=15
            )
            if r.status_code == 200:
                try: return r.json().get("LinkId") or r.json().get("linkId")
                except: pass
            return None

        def _aplicar_link_produto(session, account, produto_id, link_id):
            link_id = link_id.lower()
            r = session.get(
                f"https://{account}.myvtex.com/api/catalog/pvt/product/{produto_id}",
                timeout=15
            )
            if r.status_code != 200: return
            data = r.json()
            if data.get("LinkId") == link_id: return
            data["LinkId"] = link_id
            session.put(
                f"https://{account}.myvtex.com/api/catalog/pvt/product/{produto_id}",
                json=data, timeout=15
            )

        def _criar_vinculo_seller(session, account, seller_id, sku_mkt, sku_brshop, log):
            payload = {
                "SellerId": seller_id, "StockKeepingUnitId": sku_mkt,
                "SellerStockKeepingUnitId": sku_brshop, "IsActive": False, "SalesChannel": 1,
            }
            for base in [f"https://{account}.vtexcommercestable.com.br", f"https://{account}.myvtex.com"]:
                r = session.post(f"{base}/api/catalog_system/pvt/skuseller/insertion", json=payload, timeout=15)
                if r.status_code in (200, 201, 204):
                    log(f"🔗 Vínculo {seller_id}: OK")
                    return
            log(f"❌ Vínculo {seller_id}: {r.status_code}")

        # ── Specs ──
        def _buscar_product_id_do_sku(session, account, sku_id):
            r = session.get(
                f"https://{account}.myvtex.com/api/catalog/pvt/stockkeepingunit/{sku_id}",
                timeout=15
            )
            if r.status_code == 200:
                try: return r.json().get("ProductId")
                except: pass
            return None

        def _ler_specs(session, account, product_id):
            r = session.get(
                f"https://{account}.myvtex.com/api/catalog/pvt/product/{product_id}/specification",
                headers={"Content-Type": "application/json"}, timeout=15
            )
            if r.status_code == 200:
                try: return r.json()
                except: pass
            return []

        def _deletar_specs(session, account, product_id):
            for spec in _ler_specs(session, account, product_id):
                sid = spec.get("Id")
                if sid:
                    session.delete(
                        f"https://{account}.myvtex.com/api/catalog/pvt/product/{product_id}/specification/{sid}",
                        timeout=15
                    )

        def _gravar_spec(session, account, product_id, field_id, text_value=None, field_value_id=None):
            payload = {"FieldId": field_id, "FieldValueId": field_value_id} if field_value_id else \
                      {"FieldId": field_id, "Text": str(text_value or "")}
            r = session.post(
                f"https://{account}.myvtex.com/api/catalog/pvt/product/{product_id}/specification",
                headers={"Content-Type": "application/json"}, json=payload, timeout=15
            )
            return r.status_code in (200, 201)

        def _extrair_model_do_fcode(ref_code):
            ref = ref_code.strip()
            if re.match(r'^[Ff]-', ref): ref = ref[2:]
            partes = ref.split("-")
            return partes[0] if len(partes) >= 2 else ref

        def _copiar_specs_produto(session, account, sku_comp_id, product_id_combo,
                                   nome_combo, ref_combo, session_r=None, account_r=None, log=print):
            sess_r = session_r or session
            acct_r = account_r or account
            pid_comp = _buscar_product_id_do_sku(sess_r, acct_r, sku_comp_id)
            if not pid_comp: return
            specs = _ler_specs(sess_r, acct_r, pid_comp)
            if not specs: return
            idx = {s.get("Name", "").strip().lower(): s for s in specs}

            def gv(n): s = idx.get(n.lower(), {}); return s.get("Value") or s.get("Text") or ""
            def gf(n): s = idx.get(n.lower(), {}); return s.get("FieldId")

            model_val  = gv("Model") or _extrair_model_do_fcode(ref_combo)
            anatel_val = gv("Anatel")
            meli_title = f"Samsung Combo {nome_combo}"

            overrides = {
                "brand": ("Brand", SPEC_BRAND), "model": ("Model", model_val),
                "condition": ("Condition", SPEC_CONDITION), "anatel": ("Anatel", anatel_val),
                "meli_shipping_mode": ("meli_shipping_mode", SPEC_SHIPPING),
                "manufacturer": ("Manufacturer", SPEC_MANUFACTURER),
            }
            _deletar_specs(session, account, product_id_combo)
            ok = 0
            nomes_gravados = set()
            meli_fid = None
            _EANS = {"ean", "gtin", "barcode", "codigo de barras", "código de barras"}

            for spec in specs:
                nl = spec.get("Name", "").strip().lower()
                fid = spec.get("FieldId")
                if not fid: continue
                if nl in _EANS: continue
                if nl in ("meli_title", "meli title"):
                    meli_fid = fid
                    nomes_gravados.add(nl)
                    continue
                if nl in overrides:
                    _, val = overrides[nl]
                    sucesso = _gravar_spec(session, account, product_id_combo, fid, text_value=val)
                else:
                    fvid = spec.get("FieldValueId")
                    txt  = spec.get("Value") or spec.get("Text") or ""
                    sucesso = _gravar_spec(session, account, product_id_combo, fid,
                                          text_value=txt if not fvid else None,
                                          field_value_id=fvid if fvid else None)
                nomes_gravados.add(nl)
                if sucesso: ok += 1

            for nl, (ne, val) in overrides.items():
                if nl not in nomes_gravados:
                    fid = gf(ne) or gf(nl)
                    if fid and _gravar_spec(session, account, product_id_combo, fid, text_value=val):
                        ok += 1

            fid_meli = meli_fid or gf("Meli_Title") or gf("meli_title")
            if fid_meli:
                if _gravar_spec(session, account, product_id_combo, fid_meli, text_value=meli_title):
                    ok += 1
            log(f"📋 Specs produto: {ok} copiadas")

        def _copiar_specs_sku(session, account, sku_orig, sku_dest,
                               session_r=None, account_r=None, log=print):
            sess_r = session_r or session
            acct_r = account_r or account
            r = sess_r.get(
                f"https://{acct_r}.vtexcommercestable.com.br/api/catalog_system/pvt/sku/stockkeepingunitbyid/{sku_orig}",
                timeout=15
            )
            if r.status_code != 200: return
            specs = r.json().get("SkuSpecifications") or []
            _EANS = {"ean", "gtin", "barcode", "codigo de barras", "código de barras"}
            ok = 0
            for s in specs:
                fid  = s.get("FieldId")
                nome = s.get("FieldName") or ""
                if nome.strip().lower() in _EANS: continue
                vals = s.get("FieldValues") or []
                txt  = vals[0] if vals and isinstance(vals[0], str) else ""
                url  = f"https://{account}.myvtex.com/api/catalog/pvt/stockkeepingunit/{sku_dest}/specificationvalue"
                r2   = session.put(url, json={"FieldId": fid, "FieldValue": str(txt or "")}, timeout=15)
                if r2.status_code in (200, 201): ok += 1
            log(f"📋 Specs SKU: {ok} copiadas")

        def _copiar_dimensoes(session, account, sku_comp, sku_combo, session_r=None, log=print):
            sess_r = session_r or session
            acct_r = BRSHOP_ACCOUNT if session_r else account
            r_orig = sess_r.get(
                f"https://{acct_r}.myvtex.com/api/catalog/pvt/stockkeepingunit/{sku_comp}",
                timeout=15
            )
            r_dest = session.get(
                f"https://{account}.myvtex.com/api/catalog/pvt/stockkeepingunit/{sku_combo}",
                timeout=15
            )
            if r_orig.status_code != 200 or r_dest.status_code != 200: return
            orig = r_orig.json()
            excluir = {"NameComplete", "CreationDate", "ModifiedDate", "AlternateIds", "AlternateIdValues"}
            payload = {k: v for k, v in r_dest.json().items() if k not in excluir}
            mapa = {
                "PackagedWeightKg": ["PackagedWeightKg", "RealWeightKg", "WeightKg"],
                "PackagedWidth":    ["PackagedWidth", "RealWidth", "Width"],
                "PackagedHeight":   ["PackagedHeight", "RealHeight", "Height"],
                "PackagedLength":   ["PackagedLength", "RealLength", "Length"],
            }
            for co, cd in mapa.items():
                v = orig.get(co)
                if v:
                    for c in cd: payload[c] = v
            r2 = session.put(
                f"https://{account}.myvtex.com/api/catalog/pvt/stockkeepingunit/{sku_combo}",
                json=payload, timeout=15
            )
            if r2.status_code in (200, 204): log("📐 Dimensões copiadas")

        # ── Imagens ──
        def _listar_imagens(session, account, sku_id):
            r = session.get(
                f"https://{account}.vtexcommercestable.com.br/api/catalog_system/pvt/sku/stockkeepingunitbyid/{sku_id}",
                timeout=15
            )
            return r.json().get("Images", []) if r.status_code == 200 else []

        def _deletar_imagens(session, account, sku_id):
            r = session.get(
                f"https://{account}.myvtex.com/api/catalog/pvt/stockkeepingunit/{sku_id}/file",
                timeout=15
            )
            if r.status_code != 200: return
            try:
                for arq in (r.json() if isinstance(r.json(), list) else []):
                    fid = arq.get("Id") or arq.get("SkuFileId")
                    if fid:
                        session.delete(
                            f"https://{account}.myvtex.com/api/catalog/pvt/stockkeepingunit/{sku_id}/file/{fid}",
                            timeout=15
                        )
            except: pass

        def _inserir_imagem(session, account, sku_id, url, name="image"):
            payload = {"IsMain": False, "Label": "", "Name": name, "Text": "", "Url": url}
            for base in [f"https://{account}.myvtex.com", f"https://{account}.vtexcommercestable.com.br"]:
                r = session.post(
                    f"{base}/api/catalog/pvt/stockkeepingunit/{sku_id}/file",
                    json=payload, timeout=15
                )
                if r.status_code in (200, 201): return True
            return False

        def _inserir_imagens_combo(session, account, sku_combo, skus_comps,
                                    session_r=None, account_r=None, log=print):
            _deletar_imagens(session, account, sku_combo)
            # Imagem fixa
            fila = [{"url": _URL_IMAGEM_FIXA_FALLBACK, "name": "img-combos"}]
            n = len(skus_comps)
            if n <= 2:   indices_por = [[0, 1, -1]] * n
            elif n == 3: indices_por = [[0, -1]] * n
            elif n == 4: indices_por = [[0, -1], [0, -1], [0], [0]]
            elif n == 5: indices_por = [[0, -1]] + [[0]] * 4
            else:        indices_por = [[0]] * n

            for i, sku_c in enumerate(skus_comps):
                sr = session_r or session
                ar = account_r or account
                imgs = _listar_imagens(sr, ar, sku_c)
                if not imgs: continue
                for idx in (indices_por[i] if i < len(indices_por) else [0]):
                    pos = idx if idx >= 0 else len(imgs) + idx
                    pos = max(0, min(pos, len(imgs) - 1))
                    img = imgs[pos]
                    url_img = img.get("ImageUrl", "")
                    if url_img:
                        fila.append({"url": url_img, "name": img.get("ImageName") or f"img-comp-{i+1}"})

            ok = 0
            for item in fila:
                if _inserir_imagem(session, account, sku_combo, item["url"], item["name"]):
                    ok += 1
                time.sleep(0.4)
            log(f"🖼️ Imagens: {ok}/{len(fila)} inseridas")

        # ── Criar Produto / Combo na brshop ──
        def _criar_combo_brshop(session, ref, nome, bullets, cat_id, log):
            nome_titulo = _truncar_titulo(nome, 60)
            base_link = _gerar_link(nome, title_case=True)
            for link_id in [base_link, f"{base_link}-{str(ref).lower()}", f"{base_link}-{int(time.time())}"]:
                payload = {
                    "Name": nome_titulo, "DepartmentId": 6, "CategoryId": int(cat_id),
                    "BrandId": BRAND_ID_BRSHOP, "LinkId": link_id, "RefId": str(ref),
                    "IsVisible": False, "Description": nome_titulo,
                    "DescriptionShort": bullets, "Title": nome_titulo,
                }
                r = session.post(
                    f"https://{BRSHOP_ACCOUNT}.myvtex.com/api/catalog/pvt/product",
                    json=payload, timeout=15
                )
                if r.status_code in (200, 201):
                    try:
                        product_id = r.json()["Id"]
                        time.sleep(2)
                        r2 = session.post(
                            f"https://{BRSHOP_ACCOUNT}.myvtex.com/api/catalog/pvt/stockkeepingunit",
                            json={"ProductId": product_id, "Name": "Combo", "RefId": str(ref), "IsActive": False},
                            timeout=15
                        )
                        if r2.status_code in (200, 201):
                            sku_id = r2.json()["Id"]
                            log(f"✅ brshop: produto {product_id} / SKU {sku_id}")
                            return sku_id
                    except: pass
                else:
                    log(f"⚠️ Tentativa link '{link_id}': {r.status_code}")
            return None

        def _garantir_combo_brshop(session, ref, nome, bullets, cat_id, log):
            sku = _buscar_sku_por_refid(session, BRSHOP_ACCOUNT, ref)
            if sku:
                log(f"ℹ️ brshop: SKU já existe ({sku})")
                return sku
            return _criar_combo_brshop(session, ref, nome, bullets, cat_id, log)

        def _criar_produto_basico(session, account, ref, nome, bullets, cat_id, brand_id, link_fixo, log):
            nome_titulo = _truncar_titulo(nome, 60)
            base_link = (link_fixo.lower() if link_fixo else None) or _gerar_link(nome, title_case=False)
            for link_id in [base_link, f"{base_link}-{str(ref).lower()}", f"{base_link}-{int(time.time())}"]:
                payload = {
                    "Name": nome_titulo, "CategoryId": int(cat_id), "BrandId": brand_id,
                    "LinkId": link_id, "RefId": str(ref), "IsVisible": False,
                    "Description": nome_titulo, "DescriptionShort": bullets, "Title": nome_titulo,
                }
                r = session.post(
                    f"https://{account}.myvtex.com/api/catalog/pvt/product",
                    json=payload, timeout=15
                )
                if r.status_code in (200, 201):
                    try:
                        pid = r.json()["Id"]
                        time.sleep(1)
                        r2 = session.post(
                            f"https://{account}.myvtex.com/api/catalog/pvt/stockkeepingunit",
                            json={"ProductId": pid, "Name": "Combo", "RefId": str(ref), "IsActive": False},
                            timeout=15
                        )
                        if r2.status_code in (200, 201):
                            sku_id = r2.json()["Id"]
                            log(f"✅ {account}: produto {pid} / SKU {sku_id}")
                            return sku_id
                    except: pass
                else:
                    resp = r.text.strip()
                    log(f"⚠️ [{account}] link '{link_id}': {r.status_code}")
                    if not (r.status_code in (400, 409) and "link" in resp.lower()):
                        break
            return None

        def _garantir_produto_basico(session, account, ref, nome, bullets, cat_id, brand_id,
                                      ean, link_fixo, log):
            sku = _buscar_sku_por_refid(session, account, ref)
            if sku:
                log(f"ℹ️ {account}: SKU já existe ({sku})")
                _adicionar_ean(session, account, sku, ean, log)
                if link_fixo:
                    pid = _pegar_produto_id(session, account, sku)
                    if pid: _aplicar_link_produto(session, account, pid, link_fixo)
                return sku
            sku_novo = _criar_produto_basico(session, account, ref, nome, bullets,
                                              cat_id, brand_id, link_fixo, log)
            if sku_novo:
                _adicionar_ean(session, account, sku_novo, ean, log)
            return sku_novo

        # ── Categorias (simplificado — usa ID direto da planilha ou fallback) ──
        def _buscar_cat_brshop(session, cat_txt):
            """Tenta encontrar a categoria na brshop pelo nome. Fallback: 5."""
            if _vazio(cat_txt): return 5
            try:
                r = session.get(
                    f"https://{BRSHOP_ACCOUNT}.myvtex.com/api/catalog_system/pub/category/tree/10",
                    timeout=15
                )
                if r.status_code != 200: return 5
                cats = r.json()
                sep = "|" if "|" in str(cat_txt) else "/"
                partes = [p.strip().lower() for p in str(cat_txt).split(sep) if p.strip()]

                def buscar(lista, nivel=0):
                    if nivel >= len(partes): return None
                    for c in lista:
                        if _normalizar(c.get("name", "")) == _normalizar(partes[nivel]):
                            if nivel == len(partes) - 1: return c["id"]
                            res = buscar(c.get("children", []), nivel + 1)
                            return res if res else c["id"]
                    return None

                cat_id = buscar(cats)
                return cat_id if cat_id else 5
            except:
                return 5

        # ── Processamento principal de um combo ──
        def _processar_combo(ref_str, nome, ean, bullets, cat_txt, grupo,
                              sess_br, sess_epp, sess_b2b,
                              fazer_brshop, fazer_epp, fazer_b2b,
                              log):

            sku_brshop    = None
            produto_br    = None
            link_brshop   = None
            sku1_comp     = None
            skus_comps    = []

            # ── BRSHOP ──
            if fazer_brshop:
                cat_br = _buscar_cat_brshop(sess_br, cat_txt)
                sku_brshop = _garantir_combo_brshop(sess_br, ref_str, nome, bullets, cat_br, log)
                if not sku_brshop:
                    log("❌ Falha ao criar/encontrar combo na brshop.")
                    return

                produto_br = _pegar_produto_id(sess_br, BRSHOP_ACCOUNT, sku_brshop)
                if produto_br:
                    _atualizar_bullets(sess_br, BRSHOP_ACCOUNT, produto_br, bullets, log)
                link_brshop = _buscar_link_produto(sess_br, BRSHOP_ACCOUNT, produto_br) if produto_br else None

                _virar_kit(sess_br, BRSHOP_ACCOUNT, sku_brshop)
                _adicionar_ean(sess_br, BRSHOP_ACCOUNT, sku_brshop, ean, log)

                preco_total = 0.0
                for _, row in grupo.iterrows():
                    ref_comp = row.get(COL_REF_COMPONENTE)
                    preco_u  = _tratar_preco(row.get(COL_PRECO))
                    qtd      = int(row[COL_QTD]) if COL_QTD in row and not _vazio(row.get(COL_QTD)) else 1
                    if _vazio(ref_comp): continue
                    sku_c = _buscar_sku_por_refid(sess_br, BRSHOP_ACCOUNT, ref_comp)
                    if not sku_c:
                        log(f"⚠️ Componente não encontrado: {ref_comp}")
                        continue
                    if sku1_comp is None: sku1_comp = sku_c
                    skus_comps.append(sku_c)
                    _adicionar_sku_kit(sess_br, BRSHOP_ACCOUNT, sku_brshop, sku_c, qtd, log)
                    if preco_u is not None:
                        preco_total += preco_u * qtd
                    if produto_br:
                        time.sleep(2)
                        _atualizar_preco_componente(sess_br, BRSHOP_ACCOUNT, sku_brshop, produto_br, sku_c, preco_u, log)

                _corrigir_preco_combo(sess_br, BRSHOP_ACCOUNT, sku_brshop, preco_total, log)

                if sku1_comp and produto_br:
                    _copiar_specs_produto(sess_br, BRSHOP_ACCOUNT, sku1_comp, produto_br, nome, ref_str, log=log)
                    _copiar_specs_sku(sess_br, BRSHOP_ACCOUNT, sku1_comp, sku_brshop, log=log)
                    _copiar_dimensoes(sess_br, BRSHOP_ACCOUNT, sku1_comp, sku_brshop, log=log)
                    _adicionar_ean(sess_br, BRSHOP_ACCOUNT, sku_brshop, ean, log)

                if produto_br:
                    _inserir_politica(sess_br, BRSHOP_ACCOUNT, produto_br, log)

                if skus_comps:
                    _inserir_imagens_combo(sess_br, BRSHOP_ACCOUNT, sku_brshop, skus_comps, log=log)

            else:
                # Busca SKU existente na brshop para vincular EPP/B2B
                sku_brshop = _buscar_sku_por_refid(sess_br, BRSHOP_ACCOUNT, ref_str)
                if not sku_brshop:
                    log("❌ SKU não encontrado na brshop.")
                    return
                produto_br  = _pegar_produto_id(sess_br, BRSHOP_ACCOUNT, sku_brshop)
                link_brshop = _buscar_link_produto(sess_br, BRSHOP_ACCOUNT, produto_br) if produto_br else None
                for _, row in grupo.iterrows():
                    ref_comp = row.get(COL_REF_COMPONENTE)
                    if _vazio(ref_comp): continue
                    sku_c = _buscar_sku_por_refid(sess_br, BRSHOP_ACCOUNT, ref_comp)
                    if sku_c:
                        if sku1_comp is None: sku1_comp = sku_c
                        skus_comps.append(sku_c)

            # ── EPP ──
            if fazer_epp and sess_epp:
                sku_epp = _garantir_produto_basico(
                    sess_epp, EPP_ACCOUNT, ref_str, nome, bullets,
                    244, BRAND_ID_EPP, ean, link_brshop, log  # cat 244 = Combos TV/Áudio EPP (fallback)
                )
                if sku_epp:
                    prod_epp = _pegar_produto_id(sess_epp, EPP_ACCOUNT, sku_epp)
                    if prod_epp:
                        _inserir_politica(sess_epp, EPP_ACCOUNT, prod_epp, log)
                        if sku1_comp:
                            _copiar_specs_produto(sess_epp, EPP_ACCOUNT, sku1_comp, prod_epp,
                                                   nome, ref_str, sess_br, BRSHOP_ACCOUNT, log)
                    if sku1_comp:
                        _copiar_specs_sku(sess_epp, EPP_ACCOUNT, sku1_comp, sku_epp,
                                          sess_br, BRSHOP_ACCOUNT, log)
                        _copiar_dimensoes(sess_epp, EPP_ACCOUNT, sku1_comp, sku_epp, sess_br, log)
                        _adicionar_ean(sess_epp, EPP_ACCOUNT, sku_epp, ean, log)
                    if skus_comps:
                        _inserir_imagens_combo(sess_epp, EPP_ACCOUNT, sku_epp, skus_comps,
                                               sess_br, BRSHOP_ACCOUNT, log)
                    for seller in SELLERS_EPP:
                        _criar_vinculo_seller(sess_epp, EPP_ACCOUNT, seller, sku_epp, sku_brshop, log)

            # ── B2B ──
            if fazer_b2b and sess_b2b:
                sku_b2b = _garantir_produto_basico(
                    sess_b2b, B2B_ACCOUNT, ref_str, nome, bullets,
                    9437, BRAND_ID_B2B, ean, link_brshop, log  # cat 9437 = Combos B2B (fallback)
                )
                if sku_b2b:
                    prod_b2b = _pegar_produto_id(sess_b2b, B2B_ACCOUNT, sku_b2b)
                    if prod_b2b:
                        _inserir_politica(sess_b2b, B2B_ACCOUNT, prod_b2b, log)
                        if sku1_comp:
                            _copiar_specs_produto(sess_b2b, B2B_ACCOUNT, sku1_comp, prod_b2b,
                                                   nome, ref_str, sess_br, BRSHOP_ACCOUNT, log)
                    if sku1_comp:
                        _copiar_specs_sku(sess_b2b, B2B_ACCOUNT, sku1_comp, sku_b2b,
                                          sess_br, BRSHOP_ACCOUNT, log)
                        _copiar_dimensoes(sess_b2b, B2B_ACCOUNT, sku1_comp, sku_b2b, sess_br, log)
                        _adicionar_ean(sess_b2b, B2B_ACCOUNT, sku_b2b, ean, log)
                    if skus_comps:
                        _inserir_imagens_combo(sess_b2b, B2B_ACCOUNT, sku_b2b, skus_comps,
                                               sess_br, BRSHOP_ACCOUNT, log)
                    for seller in SELLERS_B2B:
                        _criar_vinculo_seller(sess_b2b, B2B_ACCOUNT, seller, sku_b2b, sku_brshop, log)

        # ============================================================
        # UI — COMBO CREATOR
        # ============================================================
        if "cc_step" not in st.session_state:
            st.session_state.cc_step = "destino"

        # ── PASSO 1: Destino ──
        if st.session_state.cc_step == "destino":
            st.markdown("### 🎯 Passo 1: Onde criar o combo?")

            col1, col2 = st.columns(2)
            with col1:
                if st.button("🛒  Brshop", use_container_width=True,
                             help="Cria combo completo SOMENTE na brshop"):
                    st.session_state.cc_destino = "brshop"
                    st.session_state.cc_step = "cookies"
                    st.rerun()
                if st.button("🏢  B2B", use_container_width=True,
                             help="Busca SKU na brshop, cria básico na B2B + vínculo"):
                    st.session_state.cc_destino = "b2b"
                    st.session_state.cc_step = "cookies"
                    st.rerun()
            with col2:
                if st.button("🏪  EPP", use_container_width=True,
                             help="Busca SKU na brshop, cria básico na EPP + vínculo"):
                    st.session_state.cc_destino = "epp"
                    st.session_state.cc_step = "cookies"
                    st.rerun()
                if st.button("🌐  Todos", use_container_width=True, type="primary",
                             help="Cria na brshop + EPP + B2B com vínculos"):
                    st.session_state.cc_destino = "todos"
                    st.session_state.cc_step = "cookies"
                    st.rerun()

            st.info("ℹ️ O cookie da **brshop** é sempre necessário (EPP/B2B precisam dele para buscar SKUs existentes).")

        # ── PASSO 2: Cookies ──
        elif st.session_state.cc_step == "cookies":
            destino = st.session_state.cc_destino
            st.markdown(f"### 🔐 Passo 2: Cookies VTEX  *(destino: **{destino}**)*")
            st.caption("DevTools (F12) → Network → F5 → clique em qualquer requisição → Request Headers → Cookie")

            fazer_epp = destino in ("epp", "todos")
            fazer_b2b = destino in ("b2b", "todos")

            ck_br  = st.text_input("Cookie — samsungbrshop", type="password", key="cc_ck_br")
            ck_epp = st.text_input("Cookie — samsungbrepp2", type="password", key="cc_ck_epp") if fazer_epp else ""
            ck_b2b = st.text_input("Cookie — samsungbrb2b",  type="password", key="cc_ck_b2b") if fazer_b2b else ""

            col_v, col_b = st.columns([3, 1])
            with col_v:
                if st.button("✅ Validar e Continuar", type="primary", use_container_width=True, key="cc_btn_valid"):
                    erros = []
                    if not ck_br: erros.append("Cookie da brshop obrigatório.")

                    if not erros:
                        sess_br = _criar_sessao(_normalizar_cookie(ck_br))
                        if not _testar_login(sess_br, BRSHOP_ACCOUNT):
                            erros.append("Cookie brshop inválido ou expirado.")
                        else:
                            st.session_state.cc_sess_br = sess_br

                    if not erros and fazer_epp:
                        if not ck_epp: erros.append("Cookie da EPP obrigatório.")
                        else:
                            sess_epp = _criar_sessao(_normalizar_cookie(ck_epp))
                            if not _testar_login(sess_epp, EPP_ACCOUNT):
                                erros.append("Cookie EPP inválido ou expirado.")
                            else:
                                st.session_state.cc_sess_epp = sess_epp

                    if not erros and fazer_b2b:
                        if not ck_b2b: erros.append("Cookie da B2B obrigatório.")
                        else:
                            sess_b2b = _criar_sessao(_normalizar_cookie(ck_b2b))
                            if not _testar_login(sess_b2b, B2B_ACCOUNT):
                                erros.append("Cookie B2B inválido ou expirado.")
                            else:
                                st.session_state.cc_sess_b2b = sess_b2b

                    if erros:
                        for e in erros: st.error(e)
                    else:
                        if not fazer_epp: st.session_state.cc_sess_epp = None
                        if not fazer_b2b: st.session_state.cc_sess_b2b = None
                        st.success("✅ Todos os cookies validados!")
                        st.session_state.cc_step = "planilha"
                        st.rerun()
            with col_b:
                if st.button("← Voltar", use_container_width=True, key="cc_btn_back_ck"):
                    st.session_state.cc_step = "destino"
                    st.rerun()

        # ── PASSO 3: Upload da planilha BRUTA ──
        elif st.session_state.cc_step == "planilha":
            destino = st.session_state.cc_destino
            st.markdown(f"### 📄 Passo 3: Planilha Bruta  *(destino: **{destino}**)*")

            st.info("""
            Envie a **planilha original (bruta)**. O sistema irá:
            1. Formatá-la automaticamente (organiza colunas, gera EAN, extrai bullets)
            2. Mostrar a prévia da planilha formatada para download
            3. Perguntar se deseja subir os combos na VTEX

            **Colunas esperadas na bruta** (posições fixas):
            - Coluna C (índice 2): SKU Kit Samsung
            - Coluna D (índice 3): Descrição do Kit
            - Coluna E (índice 4): Bullet Points
            - Coluna G (índice 6): SKU do Componente
            - Coluna I (índice 8): Quantidade
            - Coluna J (índice 9): Preço
            - Coluna L (índice 11): Categoria
            """)

            up = st.file_uploader("📂 Upload da Planilha Bruta (.xlsx)", type=["xlsx"], key="cc_upload")

            col_c, col_b = st.columns([3, 1])
            with col_c:
                if up and st.button("⚙️ Formatar Planilha →", type="primary",
                                    use_container_width=True, key="cc_btn_load"):
                    try:
                        # ── Lógica de formatação (igual ao Python original) ──
                        _eans_usados: set = set()

                        def _gerar_ean_unico() -> str:
                            while True:
                                num = "789" + "".join([str(random.randint(0, 9)) for _ in range(9)])
                                if num not in _eans_usados:
                                    _eans_usados.add(num)
                                    return num

                        df_raw = pd.read_excel(up)
                        linhas_saida = []
                        i = 0

                        while i < len(df_raw):
                            sku_kit   = df_raw.iloc[i, 2]
                            descricao = df_raw.iloc[i, 3]
                            categoria = df_raw.iloc[i, 11] if df_raw.shape[1] > 11 else ""

                            if pd.isna(sku_kit):
                                i += 1
                                continue

                            descricao = re.sub(r"\bcombo\b", "", str(descricao),
                                               flags=re.IGNORECASE).strip()
                            ean_kit = _gerar_ean_unico()

                            j        = i
                            primeiro = True
                            bullets  = []

                            while j < len(df_raw) and pd.notna(df_raw.iloc[j, 6]):
                                bullet_atual = df_raw.iloc[j, 4] if df_raw.shape[1] > 4 else None
                                if bullet_atual is not None and pd.notna(bullet_atual):
                                    bt = str(bullet_atual).strip()
                                    if bt and bt not in bullets:
                                        bullets.append(bt)

                                sku_comp = df_raw.iloc[j, 6]
                                qtd      = df_raw.iloc[j, 8]  if df_raw.shape[1] > 8  else 1
                                preco    = df_raw.iloc[j, 9]  if df_raw.shape[1] > 9  else ""

                                linhas_saida.append({
                                    "SKU Kit Samsung":            sku_kit   if primeiro else "",
                                    "Descrição do Kit":           descricao if primeiro else "",
                                    "Bullet Points Kit":          "",
                                    "Link Sugerido":              "",
                                    "SKU's Componentes":          sku_comp,
                                    "DESCRIÇÃO ITEM":             "",
                                    "Qtd. Componentes":           qtd,
                                    "RRP (Preço DE) Componentes": preco,
                                    "Categoria (selecionar)":     categoria if primeiro else "",
                                    "EAN":                        ean_kit   if primeiro else "",
                                })
                                primeiro = False
                                j += 1

                            # Coloca os bullets na primeira linha do combo
                            bullets_juntos = "\n".join(bullets)
                            for k2 in range(len(linhas_saida) - 1, -1, -1):
                                if linhas_saida[k2]["SKU Kit Samsung"] == sku_kit:
                                    linhas_saida[k2]["Bullet Points Kit"] = bullets_juntos
                                    break

                            # Linha em branco separadora
                            linhas_saida.append({c: "" for c in [
                                "SKU Kit Samsung", "Descrição do Kit", "Bullet Points Kit",
                                "Link Sugerido", "SKU's Componentes", "DESCRIÇÃO ITEM",
                                "Qtd. Componentes", "RRP (Preço DE) Componentes",
                                "Categoria (selecionar)", "EAN",
                            ]})
                            i = j

                        # Remove última linha em branco se existir
                        if linhas_saida and all(v == "" for v in linhas_saida[-1].values()):
                            linhas_saida.pop()

                        df_formatado = pd.DataFrame(linhas_saida)

                        # Salva em buffer para download
                        buf = io.BytesIO()
                        df_formatado.to_excel(buf, index=False)
                        buf.seek(0)

                        # Prepara dados para a próxima etapa
                        df_exec = df_formatado.copy()
                        df_exec[COL_REF_COMBO]  = df_exec[COL_REF_COMBO].replace("", pd.NA).ffill()
                        df_exec[COL_NOME_COMBO] = df_exec[COL_NOME_COMBO].replace("", pd.NA).ffill()
                        if COL_CATEGORIA in df_exec.columns:
                            df_exec[COL_CATEGORIA] = df_exec[COL_CATEGORIA].replace("", pd.NA).ffill()

                        combos = [
                            str(r).strip()
                            for r in df_exec[COL_REF_COMBO].dropna().unique()
                            if str(r).strip()
                        ]

                        st.session_state.cc_df_formatado     = df_formatado
                        st.session_state.cc_df_formatado_buf = buf.getvalue()
                        st.session_state.cc_df               = df_exec
                        st.session_state.cc_combos           = combos
                        st.session_state.cc_step             = "preview"
                        st.rerun()

                    except Exception as e:
                        st.error(f"Erro ao formatar planilha: {e}")
            with col_b:
                if st.button("← Voltar", use_container_width=True, key="cc_btn_back_pl"):
                    st.session_state.cc_step = "cookies"
                    st.rerun()

        # ── PASSO 3b: Preview da planilha formatada ──
        elif st.session_state.cc_step == "preview":
            destino      = st.session_state.cc_destino
            df_fmt       = st.session_state.cc_df_formatado
            buf_bytes    = st.session_state.cc_df_formatado_buf
            combos       = st.session_state.cc_combos

            st.markdown("### ✅ Planilha Formatada com Sucesso!")
            st.success(f"**{len(combos)} combo(s)** encontrado(s) — EANs gerados automaticamente.")

            # Prévia da tabela
            with st.expander("👁️ Visualizar planilha formatada", expanded=True):
                st.dataframe(df_fmt, use_container_width=True, height=320)

            # Botão de download
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            st.download_button(
                label="📥 Baixar Planilha Formatada (.xlsx)",
                data=buf_bytes,
                file_name=f"kits_formatado_{timestamp}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
                key="cc_btn_download",
            )

            st.divider()
            st.markdown("**O que deseja fazer agora?**")

            col_s, col_b = st.columns(2)
            with col_s:
                if st.button("🚀 Inserir na VTEX", type="primary",
                             use_container_width=True, key="cc_btn_inserir"):
                    st.session_state.cc_step = "execucao"
                    st.rerun()
            with col_b:
                if st.button("← Nova Planilha", use_container_width=True, key="cc_btn_back_prev"):
                    st.session_state.cc_step = "planilha"
                    st.rerun()

        # ── PASSO 4: Execução ──
        elif st.session_state.cc_step == "execucao":
            destino  = st.session_state.cc_destino
            combos   = st.session_state.cc_combos
            df       = st.session_state.cc_df
            sess_br  = st.session_state.cc_sess_br
            sess_epp = st.session_state.get("cc_sess_epp")
            sess_b2b = st.session_state.get("cc_sess_b2b")

            fazer_brshop = destino in ("brshop", "todos")
            fazer_epp    = destino in ("epp", "todos")
            fazer_b2b    = destino in ("b2b", "todos")

            st.markdown(f"### 🚀 Passo 4: Executar  *(destino: **{destino}**)*")
            st.info(f"**{len(combos)} combo(s)** prontos para inserção na VTEX.")

            with st.expander("📋 Lista de combos"):
                for c in combos:
                    st.write(f"• {c}")

            col_e, col_b = st.columns([3, 1])
            with col_b:
                if st.button("← Voltar", use_container_width=True, key="cc_btn_back_ex"):
                    st.session_state.cc_step = "preview"
                    st.rerun()

            with col_e:
                if st.button("🚀 Iniciar Criação de Combos", type="primary",
                             use_container_width=True, key="cc_btn_exec"):
                    pb       = st.progress(0, text="Iniciando...")
                    log_area = st.empty()
                    todos_logs: list[str] = []

                    for i, ref_str in enumerate(combos):
                        grupo = df[df[COL_REF_COMBO].astype(str).str.strip() == ref_str]
                        if grupo.empty:
                            continue

                        nome    = str(grupo.iloc[0].get(COL_NOME_COMBO, ref_str))
                        ean     = grupo.iloc[0].get(COL_EAN)
                        bullets = _gerar_bullets_html(grupo.iloc[0].get(COL_BULLETS, ""))
                        cat_txt = grupo.iloc[0].get(COL_CATEGORIA, "")

                        logs_combo: list[str] = [f"\n{'='*50}", f"📦 {ref_str} — {nome}"]

                        def log(msg, _lc=logs_combo):
                            _lc.append(f"   {msg}")

                        pb.progress(i / len(combos), text=f"Processando {ref_str}...")

                        try:
                            _processar_combo(
                                ref_str, nome, ean, bullets, cat_txt, grupo,
                                sess_br, sess_epp, sess_b2b,
                                fazer_brshop, fazer_epp, fazer_b2b, log
                            )
                            logs_combo.append("   ✅ Concluído")
                        except Exception as ex:
                            logs_combo.append(f"   ❌ Erro inesperado: {ex}")

                        todos_logs.extend(logs_combo)
                        log_area.code("\n".join(todos_logs[-60:]), language=None)
                        pb.progress((i + 1) / len(combos),
                                    text=f"{i+1}/{len(combos)} processados")

                    pb.progress(1.0, text="✅ Finalizado!")
                    st.success(f"🔥 Finalizado! {len(combos)} combo(s) processado(s).")

                    if st.button("🏠 Nova Execução", key="cc_btn_novo"):
                        for k in ["cc_step", "cc_destino", "cc_sess_br", "cc_sess_epp",
                                  "cc_sess_b2b", "cc_df", "cc_df_formatado",
                                  "cc_df_formatado_buf", "cc_combos"]:
                            st.session_state.pop(k, None)
                        st.rerun()

    # ============================================================
    # AUTOMAÇÃO 3 — COMPRE JUNTO
    # ============================================================
    elif automacao == "🔗 Compre Junto":

        """
Compre Junto — VTEX
====================
Cole este bloco no seu app Streamlit existente (vtex_politicas.py),
ou rode standalone:  streamlit run compre_junto_streamlit.py

Dependências extras além das que você já tem:
    pip install openpyxl
"""

import io
import base64
import json
import time
import os

import pandas as pd
import requests
import streamlit as st
from openpyxl import load_workbook
from openpyxl.styles import PatternFill

# ============================================================
# CONSTANTES
# ============================================================
ENTITY = "product_group"

MAPA_CANAIS = {
    "SHOP":          ("samsungbrshop",              "1"),
    "APP":           ("samsungbrshopapp",            "45,86"),
    "ESTUDANTES":    ("samsungbrshopestudantes",     "54"),
    "PARCERIAS":     ("samsungbrshopparcerias",      "27"),
    "VIPCLUB":       ("samsungbrshopvipclub",        "74,75,76"),
    "FIDELIDADE":    ("samsungbrshopfidelidade",     "72"),
    "COLABORADORES": ("samsungbrshopcolaboradores",  "3"),
}

# ============================================================
# CSS — mesmo tema dark do vtex_politicas.py
# ============================================================
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Sora:wght@300;400;600;700&family=JetBrains+Mono:wght@400;600&display=swap');

:root {
    --bg:       #0d1117;
    --card:     #161b22;
    --border:   #30363d;
    --text:     #e6edf3;
    --subtext:  #8b949e;
    --title:    #58a6ff;
    --verde:    #2ea043;
    --vermelho: #e05252;
    --amarelo:  #f0a500;
    --roxo:     #6e57e0;
}

html, body, [data-testid="stAppViewContainer"] {
    background-color: var(--bg) !important;
    color: var(--text) !important;
    font-family: 'Sora', sans-serif !important;
}
[data-testid="stHeader"] { background: var(--bg) !important; }

h1, h2, h3 { color: var(--title) !important; font-family: 'Sora', sans-serif !important; }

input[type="text"], input[type="password"], textarea {
    background-color: var(--card) !important;
    color: var(--text) !important;
    border: 1px solid var(--border) !important;
    border-radius: 6px !important;
}
.stButton > button {
    font-family: 'Sora', sans-serif !important;
    font-weight: 600 !important;
    border-radius: 6px !important;
    border: none !important;
}
[data-testid="stFileUploader"] {
    background: var(--card) !important;
    border: 1px dashed var(--border) !important;
    border-radius: 8px !important;
}
[data-testid="stDataFrame"] {
    border: 1px solid var(--border) !important;
    border-radius: 8px !important;
}
.stProgress > div > div { background-color: var(--verde) !important; }
[data-testid="metric-container"] {
    background: var(--card) !important;
    border: 1px solid var(--border) !important;
    border-radius: 8px !important;
    padding: 16px !important;
}
details {
    background: var(--card) !important;
    border: 1px solid var(--border) !important;
    border-radius: 8px !important;
}
summary { color: var(--title) !important; font-weight: 600 !important; }
hr { border-color: var(--border) !important; }
#MainMenu, footer, header { visibility: hidden; }
</style>
""", unsafe_allow_html=True)


# ============================================================
# UTILS
# ============================================================

def descobrir_account(cookie: str) -> str:
    try:
        raw = cookie.strip()
        if raw.startswith("VtexIdclientAutCookie="):
            raw = raw[len("VtexIdclientAutCookie="):]
        payload = raw.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        decoded = base64.urlsafe_b64decode(payload)
        return json.loads(decoded)["account"]
    except Exception:
        return ""


def buscar_sku(refid: str, cookie: str, account: str) -> dict | None:
    headers = {"Cookie": f"VtexIdclientAutCookie={cookie}"}
    url     = f"https://{account}.myvtex.com/api/catalog/pvt/stockkeepingunit"
    r = requests.get(url, headers=headers, params={"refId": refid}, timeout=15)
    if r.status_code != 200:
        return None
    data = r.json()
    if not data:
        return None
    return data if isinstance(data, dict) else data[0]


def remover_duplicados(lista: list) -> list:
    vistos, resultado = set(), []
    for item in lista:
        if item not in vistos:
            vistos.add(item)
            resultado.append(item)
    return resultado


def colorir_cabecalho_bytes(df: pd.DataFrame) -> bytes:
    """Gera o Excel em memória com cabeçalho amarelo e retorna bytes."""
    buf = io.BytesIO()
    df.to_excel(buf, index=False)
    buf.seek(0)
    wb = load_workbook(buf)
    ws = wb.active
    amarelo = PatternFill(start_color="FFFF00", end_color="FFFF00", fill_type="solid")
    for cell in ws[1]:
        cell.fill = amarelo
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def inserir_vtable(df: pd.DataFrame, cookie: str, log_area, progress_bar):
    """
    Percorre o DataFrame linha a linha e faz PATCH na Vtable.
    Atualiza log e barra de progresso em tempo real.
    """
    account  = descobrir_account(cookie)
    url_patch = (
        f"https://{account}.myvtex.com"
        f"/api/dataentities/{ENTITY}/documents/?an={account}"
    )

    total    = len(df)
    log_lines = [
        f"🚀 Instância destino: **{account}**",
        f"📋 Linhas a processar: **{total}**",
        "─" * 48,
    ]
    ok_count  = 0
    err_count = 0

    for i, (_, row) in enumerate(df.iterrows(), 1):
        dados = {
            "account":    row["Account"],
            "productId":  str(row["ID Product"]),
            "skuId":      "",
            "key":        row["Nome do campo"],
            "value":      row["Valor do campo"],
            "fieldType":  row["Tipo de campo"],
            "order":      "",
            "policies":   row["Politicas comerciais (separadas por vírgula)"],
        }

        t0 = time.time()
        try:
            resp = requests.patch(
                url_patch,
                cookies={"VtexIdclientAutCookie": cookie},
                json=dados,
                timeout=20,
            )
            duracao = time.time() - t0
            if resp.status_code in (200, 201, 204):
                ok_count += 1
                log_lines.append(f"✅ Linha {i}/{total} — HTTP {resp.status_code} — {duracao:.2f}s")
            else:
                err_count += 1
                log_lines.append(
                    f"❌ Linha {i}/{total} — HTTP {resp.status_code} — {duracao:.2f}s"
                    f"\n   {resp.text[:120]}"
                )
        except Exception as e:
            err_count += 1
            log_lines.append(f"❌ Linha {i}/{total} — Erro: {e}")

        progress_bar.progress(i / total, text=f"Inserindo... {i}/{total}")
        log_area.code("\n".join(log_lines), language=None)

    log_lines.append("─" * 48)
    log_lines.append(f"🔥 Finalizado — ✅ {ok_count} OK  |  ❌ {err_count} erro(s)")
    log_area.code("\n".join(log_lines), language=None)
    progress_bar.progress(1.0, text="✅ Concluído!")
    return ok_count, err_count


# ============================================================
# INICIALIZAÇÃO DE SESSION STATE
# ============================================================
for key, default in [
    ("cj_step",       "config"),      # config | preview | inserir
    ("cj_cookie",     ""),
    ("cj_account",    ""),
    ("cj_df_result",  None),          # DataFrame resultado
    ("cj_xlsx_bytes", None),          # bytes do Excel para download
]:
    if key not in st.session_state:
        st.session_state[key] = default


# ============================================================
# HEADER
# ============================================================
st.markdown("""
<div style="text-align:center; padding: 24px 0 8px 0;">
    <span style="font-size:2.2rem; font-weight:700; color:#58a6ff;
                 font-family:'Sora',sans-serif; letter-spacing:-1px;">VTEX</span>
    <span style="font-size:2.2rem; font-weight:300; color:#e6edf3;
                 font-family:'Sora',sans-serif;"> · Compre Junto</span><br>
    <span style="color:#8b949e; font-size:.88rem; font-family:'Sora',sans-serif;">
        Geração de planilha e inserção na Vtable
    </span>
</div>
<hr style="margin: 8px 0 20px 0;">
""", unsafe_allow_html=True)

# Stepper
steps   = ["Configuração", "Preview", "Inserir na Vtable"]
step_idx = {"config": 0, "preview": 1, "inserir": 2}
cur     = step_idx.get(st.session_state.cj_step, 0)

cols_step = st.columns(3)
for i, (col, label) in enumerate(zip(cols_step, steps)):
    active = i == cur
    done   = i < cur
    color  = "#58a6ff" if active else ("#2ea043" if done else "#30363d")
    fg     = "#0d1117" if (active or done) else "#8b949e"
    prefix = "✓ " if done else f"{i+1}. "
    col.markdown(f"""
    <div style="text-align:center; padding:6px 0; border-radius:6px;
                background:{color}; color:{fg}; font-family:'Sora',sans-serif;
                font-size:.8rem; font-weight:600;">
        {prefix}{label}
    </div>""", unsafe_allow_html=True)

st.markdown("<br>", unsafe_allow_html=True)


# ============================================================
# STEP 1 — CONFIGURAÇÃO
# ============================================================
if st.session_state.cj_step == "config":
    st.markdown("### 🔐 Cookie & Planilha de Entrada")

    cookie_input = st.text_input(
        "Cookie VTEX",
        type="password",
        placeholder="VtexIdclientAutCookie=eyJ... ou apenas o token JWT",
        key="cj_cookie_input",
    )

    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown("### 📂 Planilha de Compre Junto")

    with st.expander("📋 Formato esperado da planilha", expanded=False):
        st.markdown("""
| Coluna | Descrição |
|---|---|
| `PDP Produto` | RefId do produto principal |
| `Produto Compre Junto 1`, `2`, ... | RefIds dos produtos sugeridos |
| `Canal` | Canal(is) separados por `/` — ex: `SHOP/APP` |

**Canais disponíveis:** `SHOP` · `APP` · `ESTUDANTES` · `PARCERIAS` · `VIPCLUB` · `FIDELIDADE` · `COLABORADORES`
        """)

    uploaded = st.file_uploader(
        "Selecione o arquivo Excel (.xlsx)",
        type=["xlsx"],
        key="cj_upload",
    )

    if st.button("Gerar planilha →", type="primary", use_container_width=True):
        cookie = cookie_input.strip()
        if not cookie:
            st.error("❌ Cole o cookie antes de continuar.")
            st.stop()
        if not uploaded:
            st.error("❌ Selecione a planilha de entrada.")
            st.stop()

        if cookie.startswith("VtexIdclientAutCookie="):
            cookie = cookie[len("VtexIdclientAutCookie="):]

        account = descobrir_account(cookie)
        if not account:
            st.error("❌ Cookie inválido — não foi possível extrair a account via JWT.")
            st.stop()

        # ── Processa a planilha ──
        df = pd.read_excel(uploaded, dtype=str)

        progress = st.progress(0, text="Buscando SKUs na VTEX...")
        status   = st.empty()

        cache     = {}
        resultados = []
        total_rows = len(df)

        for idx, (_, row) in enumerate(df.iterrows()):
            pdp_codigo = str(row.get("PDP Produto", "")).strip()
            if not pdp_codigo:
                continue

            status.caption(f"🔍 Linha {idx+1}/{total_rows} — buscando `{pdp_codigo}`...")

            if pdp_codigo not in cache:
                cache[pdp_codigo] = buscar_sku(pdp_codigo, cookie, account)

            pdp_data = cache[pdp_codigo]
            if not pdp_data:
                continue

            pdp_id = pdp_data.get("ProductId")

            compre_juntos = []
            for col in df.columns:
                if "Produto Compre Junto" in col:
                    valor = row.get(col)
                    if pd.isna(valor) or str(valor).strip() in ("", "nan"):
                        continue
                    codigo = str(valor).strip()
                    if codigo not in cache:
                        cache[codigo] = buscar_sku(codigo, cookie, account)
                    sku_data = cache[codigo]
                    if sku_data:
                        compre_juntos.append(str(sku_data.get("ProductId", "")))

            compre_juntos = remover_duplicados([c for c in compre_juntos if c])
            if not compre_juntos:
                continue

            valor_campo = ",".join(compre_juntos)
            canais      = str(row.get("Canal", "")).split("/")

            for canal in canais:
                canal = canal.strip().upper()
                if canal in MAPA_CANAIS:
                    acc, pol = MAPA_CANAIS[canal]
                    resultados.append({
                        "Account":    acc,
                        "ID Product": pdp_id,
                        "Nome do campo": "compre_junto",
                        "Valor do campo": valor_campo,
                        "Tipo de campo": "{{fieldType}}",
                        "Politicas comerciais (separadas por vírgula)": pol,
                    })

            progress.progress((idx + 1) / total_rows,
                              text=f"Processando... {idx+1}/{total_rows}")

        status.empty()
        progress.progress(1.0, text="✅ Concluído!")

        if not resultados:
            st.warning("⚠️ Nenhum resultado gerado. Verifique os RefIds e os canais da planilha.")
            st.stop()

        df_result = pd.DataFrame(resultados)
        xlsx_bytes = colorir_cabecalho_bytes(df_result)

        st.session_state.cj_cookie     = cookie
        st.session_state.cj_account    = account
        st.session_state.cj_df_result  = df_result
        st.session_state.cj_xlsx_bytes = xlsx_bytes
        st.session_state.cj_step       = "preview"
        st.rerun()


# ============================================================
# STEP 2 — PREVIEW
# ============================================================
elif st.session_state.cj_step == "preview":
    df_result  = st.session_state.cj_df_result
    xlsx_bytes = st.session_state.cj_xlsx_bytes

    st.success(f"✅ Planilha gerada — account: **{st.session_state.cj_account}**")
    st.markdown("### 📋 Preview do resultado")

    # Métricas
    m1, m2, m3 = st.columns(3)
    m1.metric("Total de linhas",  len(df_result))
    m2.metric("Produtos únicos",  df_result["ID Product"].nunique())
    m3.metric("Accounts envolvidas", df_result["Account"].nunique())

    st.dataframe(df_result, use_container_width=True, height=300)

    # Download
    st.download_button(
        label="⬇️  Baixar planilha (.xlsx)",
        data=xlsx_bytes,
        file_name="resultado_compre_junto_vtex.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )

    st.markdown("<br>", unsafe_allow_html=True)
    col1, col2 = st.columns(2)
    with col1:
        if st.button("← Recomeçar", use_container_width=True):
            for k in ["cj_step", "cj_cookie", "cj_account", "cj_df_result", "cj_xlsx_bytes"]:
                st.session_state.pop(k, None)
            st.rerun()
    with col2:
        if st.button("🚀 Inserir na Vtable →", type="primary", use_container_width=True):
            st.session_state.cj_step = "inserir"
            st.rerun()


# ============================================================
# STEP 3 — INSERIR NA VTABLE
# ============================================================
elif st.session_state.cj_step == "inserir":
    df_result = st.session_state.cj_df_result

    st.markdown("### 🚀 Inserindo na Vtable")
    st.caption(
        f"Account: **{st.session_state.cj_account}**  |  "
        f"Entity: `{ENTITY}`  |  {len(df_result)} linhas"
    )

    progress_bar = st.progress(0, text="Aguardando...")
    log_area     = st.empty()

    ok, erros = inserir_vtable(
        df_result,
        st.session_state.cj_cookie,
        log_area,
        progress_bar,
    )

    if erros == 0:
        st.success(f"✅ Todas as {ok} linhas inseridas com sucesso!")
    else:
        st.warning(f"⚠️ Concluído: {ok} OK · {erros} erro(s). Verifique o log acima.")

    st.markdown("<br>", unsafe_allow_html=True)
    if st.button("🏠 Recomeçar do início", type="primary", use_container_width=True):
        for k in ["cj_step", "cj_cookie", "cj_account", "cj_df_result", "cj_xlsx_bytes"]:
            st.session_state.pop(k, None)
        st.rerun()