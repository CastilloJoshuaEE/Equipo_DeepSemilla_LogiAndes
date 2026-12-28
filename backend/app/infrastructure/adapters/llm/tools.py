"""Herramientas LangChain: adaptadores delgados sobre los casos de uso.

Nombres, firmas y docstrings se conservan porque forman parte del prompt.
"""


import json

from langchain_core.tools import tool


def build_tools(use_cases) -> list:
    @tool
    def consultar_normativa(pregunta: str) -> str:
        """Consulta las reglas internas de LogiAndes.

        Toda respuesta sobre horarios, zonas, pico y placa, multas, costos y
        procedimientos debe usar esta herramienta. Internamente llama a
        `answer_policy` con top_k=4.

        Args:
            pregunta: Pregunta en lenguaje natural sobre la normativa.

        Returns:
            Respuesta del LLM basada exclusivamente en los chunks recuperados
            de la base de conocimiento, citando archivo y seccion.
        """
        return use_cases.normative.answer(pregunta, top_k=4)


    @tool
    def leer_nota_pedido_de_prueba() -> str:
        """Analiza la imagen original nota_pedido_san_roque.png con Gemini Vision.

        Se usa para demostrar el agente multimodal sin necesidad de subir una
        imagen desde el chat.

        Returns:
            Un string JSON con los campos extraidos de la nota (mercado,
            cajas, urgente, hora_limite, fecha, valida, motivo_rechazo), o un
            mensaje de error si la lectura falla.
        """
        try:
            return json.dumps(use_cases.vision.read_sample(), ensure_ascii=False)
        except Exception as exc:
            return f"No se pudo leer la nota: {exc}"


    @tool
    def buscar_mercados(consulta: str) -> str:
        """Busca mercados por nombre o similitud semantica.

        Estrategia de resolucion en tres pasos:
        1. Coincidencia por nombre completo (la consulta contiene el nombre
           oficial, sin tildes ni mayusculas).
        2. Prefijo incompleto (la consulta termina en "san" o "santa").
        3. Busqueda semantica con umbral de distancia.

        Args:
            consulta: Texto del usuario que menciona un mercado.

        Returns:
            Un string JSON con los mercados encontrados (nombre, id, lat,
            lon, zona, distancia_vectorial y ficha). Si hay ambiguedad,
            empieza con 'RESULTADOS AMBIGUOS.' y pide al usuario que elija.
        """
        return use_cases.places.search(consulta)


    @tool
    def calcular_ruta_despacho(paradas: list[dict], camion: str,
                               fecha_hora_salida: str) -> str:
        """Calcula un despacho CVRP sobre el grafo real de Quito.

        Args:
            paradas: Lista de paradas con `mercado`, `lat`, `lon`, `cajas`
                y `urgente`.
            camion: Identificador del camion (LA-01, LA-02 o LA-03).
            fecha_hora_salida: Fecha y hora en formato AAAA-MM-DD HH:MM.

        Returns:
            Un string JSON con el plan completo o un mensaje de error de
            validacion en espanol.
        """
        try:
            result = use_cases.planning.single(paradas, camion, fecha_hora_salida)
            return json.dumps(result, ensure_ascii=False, indent=2)
        except ValueError as exc:
            return f"ERROR DE VALIDACION: {exc}"
        except Exception as exc:
            return f"ERROR AL CALCULAR LA RUTA: {type(exc).__name__}: {exc}"


    @tool
    def registrar_despacho(fecha: str, camion: str, conductor: str,
                           mercados: list[str], cajas: dict,
                           kilometros: float, duracion: str, costo: float) -> str:
        """Registra un despacho solo si estan presentes y son validos los ocho
        datos obligatorios de la Politica de Despacho, seccion 10.

        Args:
            fecha: Fecha del despacho en formato AAAA-MM-DD.
            camion: Identificador del camion (LA-01, LA-02 o LA-03).
            conductor: Nombre completo del conductor.
            mercados: Lista de nombres oficiales de los mercados.
            cajas: Diccionario mercado -> cantidad de cajas (enteros > 0).
            kilometros: Kilometros totales del despacho (numero > 0).
            duracion: Duracion en minutos (numero) o formato HH:MM.
            costo: Costo total en USD (numero > 0).

        Returns:
            Un string JSON con el resultado del registro. Si el despacho se
            registro, incluye `registrado: true` y la ruta del archivo. Si no,
            incluye `registrado: false` y el motivo del rechazo.
        """
        result = use_cases.audit.register({
            "fecha": fecha, "camion": camion, "conductor": conductor,
            "mercados": mercados, "cajas": cajas, "kilometros": kilometros,
            "duracion": duracion, "costo": costo,
        })
        return json.dumps(result, ensure_ascii=False)


    @tool
    def calcular_rutas_multiples(camiones: list[dict], fecha_hora_salida: str) -> str:
        """Calcula el plan de varios camiones en una sola operacion.

        Genera un solo mapa con todas las rutas, usando un color distinto por
        camion. Es la tool que debe usar el orquestador cuando el usuario pide
        planificar con dos o mas camiones.

        Args:
            camiones: Lista de diccionarios, cada uno con:
                - ``camion``: identificador (LA-01, LA-02, LA-03).
                - ``paradas``: lista de paradas con mercado, lat, lon, cajas, urgente.
            fecha_hora_salida: Fecha y hora en formato AAAA-MM-DD HH:MM.

        Returns:
            Un string JSON con el plan de cada camion, los totales y la ruta
            del mapa unico con todas las rutas.
        """
        try:
            result = use_cases.planning.multiple(camiones, fecha_hora_salida)
            return json.dumps(result, ensure_ascii=False, indent=2)
        except ValueError as exc:
            return f"ERROR DE VALIDACION: {exc}"
        except Exception as exc:
            return f"ERROR AL CALCULAR LAS RUTAS: {type(exc).__name__}: {exc}"

    return [consultar_normativa, buscar_mercados, calcular_ruta_despacho,
            calcular_rutas_multiples, registrar_despacho,
            leer_nota_pedido_de_prueba]
