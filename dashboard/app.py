import streamlit as st
import pandas as pd
import httpx
from datetime import datetime, timezone


# Configuration de la page
st.set_page_config(
    page_title="P14 Industrial IoT",
    page_icon="🏭",
    layout="wide",
    initial_sidebar_state="expanded"
)

API_URL = "http://127.0.0.1:8000"


# Communication avec FastAPI
def get_data(endpoint, **params):
    try:
        response = httpx.get(
            API_URL + endpoint,
            params=params,
            timeout=10
        )

        response.raise_for_status()
        return response.json()

    except httpx.HTTPError as error:
        st.error(f"Erreur API : {error}")
        return {}


# Barre latérale
st.sidebar.title("🏭 Industrial IoT")

st.sidebar.caption("Projet P14 — Supervision industrielle")

st.sidebar.divider()

machine = st.sidebar.selectbox(
    "Sélectionner une machine",
    [f"M{i:02d}" for i in range(1, 21)],
    index=4
)

day = st.sidebar.date_input(
    "Date de consultation (UTC)",
    datetime.now(timezone.utc).date()
)

auto_refresh = st.sidebar.toggle(
    "Actualisation automatique",
    value=True
)

st.sidebar.button("🔄 Actualiser")

st.sidebar.divider()

st.sidebar.info(
    "Technologies utilisées\n\n"
    "• Redis Streams\n\n"
    "• Redis Hashes & Sets\n\n"
    "• Apache Cassandra\n\n"
    "• FastAPI\n\n"
    "• Streamlit"
)


# Titre principal
st.title("🏭 Supervision industrielle IoT")

st.caption(
    "Surveillance en temps réel et analyse historique "
    "des machines industrielles"
)


# Dashboard principal
@st.fragment(run_every="10s" if auto_refresh else None)
def dashboard():

    # Vérification de l'API
    health = get_data("/health")

    if not health:
        st.error("Le serveur FastAPI est indisponible.")
        return

    col1, col2, col3 = st.columns(3)

    col1.success("🟢 API opérationnelle")

    col2.success(
        f"Redis : {health.get('redis', 'inconnu')}"
    )

    col3.info(
        f"Historique : {health.get('history_backend', 'inconnu')}"
    )

    st.caption(
        "Dernière actualisation : "
        + datetime.now(timezone.utc).strftime("%H:%M:%S UTC")
    )

    st.divider()

    # Statistiques globales
    st.subheader("📊 Statistiques globales")

    stats = get_data("/stats")

    if stats:

        c1, c2, c3, c4 = st.columns(4)

        c1.metric(
            "Mesures traitées",
            stats.get("processed", 0)
        )

        c2.metric(
            "Mesures rejetées",
            stats.get("rejected", 0)
        )

        c3.metric(
            "Alertes détectées",
            stats.get("alerts", 0)
        )

        c4.metric(
            "Machines en alerte",
            stats.get("machines_in_alert", 0)
        )

    st.divider()

    # État actuel des machines
    st.subheader("⚙️ État actuel des machines")

    machines = get_data("/machines")

    if machines.get("machines"):

        df = pd.DataFrame(machines["machines"])

        df["in_alert"] = df["in_alert"].astype(str).map({
            "1": "🔴 Alerte",
            "0": "🟢 Normal"
        })

        df = df.sort_values("machine_id")

        df = df.rename(columns={
            "machine_id": "Machine",
            "measured_at": "Dernière mesure",
            "temperature": "Température (°C)",
            "pressure": "Pression (bar)",
            "vibration": "Vibration (mm/s)",
            "status": "Statut",
            "in_alert": "État",
            "last_stream_id": "Stream ID"
        })

        st.dataframe(
            df,
            use_container_width=True,
            hide_index=True,
            height=350
        )

        st.caption(
            f"{len(df)} machines disponibles sur 20"
        )

    else:
        st.info("Aucune machine disponible.")

    st.divider()

    # Détails d'une machine
    st.subheader(f"🔍 Détails de la machine {machine}")

    current = get_data(f"/machines/{machine}")

    if current:

        if str(current.get("in_alert")) == "1":
            st.error(
                f"⚠️ La machine {machine} est en alerte."
            )
        else:
            st.success(
                f"La machine {machine} est dans un état normal."
            )

        c1, c2, c3, c4 = st.columns(4)

        c1.metric(
            "Température",
            f"{current.get('temperature')} °C"
        )

        c2.metric(
            "Pression",
            f"{current.get('pressure')} bar"
        )

        c3.metric(
            "Vibration",
            f"{current.get('vibration')} mm/s"
        )

        c4.metric(
            "Statut",
            current.get("status", "-")
        )

    st.divider()

    # Historique Cassandra
    st.subheader(f"📈 Historique de {machine}")

    history = get_data(
        f"/history/{machine}",
        day=str(day),
        limit=5000
    )

    if history.get("measurements"):

        df_history = pd.DataFrame(
            history["measurements"]
        )

        df_history["measured_at"] = pd.to_datetime(
            df_history["measured_at"],
            utc=True
        )

        df_history = df_history.sort_values(
            "measured_at"
        )

        st.caption(
            f"{len(df_history)} mesures récupérées "
            f"pour le {day}"
        )

        chart_data = df_history.set_index("measured_at")

        col1, col2, col3 = st.columns(3)

        with col1:
            st.markdown("**🌡️ Température (°C)**")

            st.line_chart(
                chart_data["temperature"],
                color="#EF4444"
            )

        with col2:
            st.markdown("**🔵 Pression (bar)**")

            st.line_chart(
                chart_data["pressure"],
                color="#3B82F6"
            )

        with col3:
            st.markdown("**🟢 Vibration (mm/s)**")

            st.line_chart(
                chart_data["vibration"],
                color="#10B981"
            )

        with st.expander("Afficher les mesures détaillées"):

            st.dataframe(
                df_history,
                use_container_width=True,
                hide_index=True
            )

        csv = df_history.to_csv(index=False)

        st.download_button(
            label="📥 Télécharger l'historique CSV",
            data=csv,
            file_name=f"historique_{machine}_{day}.csv",
            mime="text/csv"
        )

    else:
        st.info(
            "Aucune mesure disponible pour cette date."
        )

    st.divider()

    # Historique des alertes
    st.subheader("🚨 Historique des alertes")

    alerts = get_data(
        "/alerts",
        day=str(day)
    )

    if alerts.get("alerts"):

        df_alerts = pd.DataFrame(alerts["alerts"])

        st.warning(
            f"{len(df_alerts)} alertes enregistrées le {day}"
        )

        df_alerts = df_alerts.rename(columns={
            "machine_id": "Machine",
            "alert_time": "Date et heure",
            "sensor_type": "Capteur",
            "value": "Valeur mesurée",
            "threshold": "Seuil critique",
            "alert_id": "Identifiant"
        })

        st.dataframe(
            df_alerts,
            use_container_width=True,
            hide_index=True
        )

    else:
        st.info("Aucune alerte disponible pour cette date.")


# Exécution du dashboard
dashboard()

st.divider()

st.caption(
    "P14 Industrial IoT | Redis • Cassandra • FastAPI • Streamlit"
)