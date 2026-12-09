"""Application use-cases: the one path both interfaces call.

`application/` holds no HTTP and no Streamlit code. It takes an `ActorContext`,
calls the existing domain services and repositories, and returns plain data.
M1 exposes reads only; `prepare_order_for` is here so a later write endpoint and
the Streamlit desk call the same code.
"""
