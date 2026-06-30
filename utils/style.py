import streamlit as st


def aplicar_estilo():
    st.markdown(
        """
        <style>
            .main-title {
                font-size: 2.1rem;
                font-weight: 700;
                color: #1f2937;
                margin-bottom: 0.2rem;
            }

            .subtitle {
                font-size: 1rem;
                color: #6b7280;
                margin-bottom: 1.5rem;
            }

            .info-card {
                background-color: #ffffff;
                padding: 1rem;
                border-radius: 14px;
                border: 1px solid #e5e7eb;
                box-shadow: 0 2px 8px rgba(0,0,0,0.04);
                margin-bottom: 1rem;
            }

            .status-ok {
                background-color: #ecfdf5;
                color: #065f46;
                padding: 0.9rem;
                border-radius: 10px;
                border: 1px solid #a7f3d0;
                margin-bottom: 1rem;
            }

            .status-alerta {
                background-color: #fffbeb;
                color: #92400e;
                padding: 0.9rem;
                border-radius: 10px;
                border: 1px solid #fde68a;
                margin-bottom: 1rem;
            }

            .status-erro {
                background-color: #fef2f2;
                color: #991b1b;
                padding: 0.9rem;
                border-radius: 10px;
                border: 1px solid #fecaca;
                margin-bottom: 1rem;
            }

            div[data-testid="stMetric"] {
                background-color: #ffffff;
                padding: 1rem;
                border-radius: 14px;
                border: 1px solid #e5e7eb;
                box-shadow: 0 2px 8px rgba(0,0,0,0.03);
            }
        </style>
        """,
        unsafe_allow_html=True,
    )
