import time

import httpx

USER_AGENT = "Mozilla/5.0 (X11; Linux) oposiciones-bot/1.0"


class Cliente:
    """Cliente HTTP con pausa entre peticiones y reintentos ante fallos de red o 5xx."""

    def __init__(self, pausa=0.25, timeout=30, reintentos=3):
        self.pausa = pausa
        self.reintentos = reintentos
        self._http = httpx.Client(
            headers={"User-Agent": USER_AGENT},
            timeout=timeout,
            follow_redirects=True,
        )

    def _peticion(self, metodo, url, **kwargs):
        ultimo_error = None

        for intento in range(self.reintentos):
            if intento:
                time.sleep(2 * intento)

            try:
                respuesta = self._http.request(metodo, url, **kwargs)
            except httpx.TransportError as error:
                ultimo_error = error
                continue
            finally:
                time.sleep(self.pausa)

            if respuesta.status_code >= 500:
                ultimo_error = httpx.HTTPStatusError(
                    f"{respuesta.status_code} en {url}",
                    request=respuesta.request,
                    response=respuesta,
                )
                continue

            return respuesta

        raise ultimo_error

    def get(self, url, **kwargs):
        return self._peticion("GET", url, **kwargs)

    def post(self, url, **kwargs):
        return self._peticion("POST", url, **kwargs)

    def close(self):
        self._http.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
