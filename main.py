#Elaborado y desarrollado por Jhon Salas
import flet as ft
import db_manager as db 
import logic
import json
import time
from datetime import datetime
from datetime import date

def main(page: ft.Page):
    # Configuración de estilo móvil/escalable
    page.title = "Gestor de Tareas Avanzado"
    page.theme_mode = ft.ThemeMode.DARK
    page.window_width = 450  
    page.window_height = 800
    page.padding = 20
    page.scroll = None
    
    db.crear_tablas()

    # Vista principal: línea de tiempo por días (tarjetas debajo)
    vista_dias = ft.Row(
        spacing=0,
        vertical_alignment=ft.CrossAxisAlignment.START,
        scroll=ft.ScrollMode.ADAPTIVE,  # horizontal para moverte entre días
        expand=True,
    )

    # La zona de tareas se mantiene "fija" (sin scroll vertical global).
    # El scroll vertical vive dentro de cada día, para que la barra horizontal no quede al final.
    tareas_area = ft.Container(expand=True, content=vista_dias)

    # Barra inferior de días (fija)
    timeline = ft.Row(spacing=10, scroll=ft.ScrollMode.ADAPTIVE)

    selected_day_key = {"value": None}
    current_filter = {"value": "TODAS"}
    current_subject_filter = {"value": "TODAS"}
    zoom = {"value": 1.0}
    theme_mode = {"value": "DARK"}
    theme_seed = {"value": "AZUL"}

    #region agent log
    def _dlog(hypothesis_id: str, message: str, data: dict | None = None, run_id: str = "pre-fix"):
        try:
            payload = {
                "sessionId": "c5be9c",
                "runId": run_id,
                "hypothesisId": hypothesis_id,
                "location": "main.py",
                "message": message,
                "data": data or {},
                "timestamp": int(time.time() * 1000),
            }
            with open("debug-c5be9c.log", "a", encoding="utf-8") as f:
                f.write(json.dumps(payload, ensure_ascii=False) + "\n")
        except Exception:
            pass
    #endregion agent log

    def z(n: int, min_value: int = 1) -> int:
        try:
            return max(min_value, int(round(n * float(zoom["value"]))))
        except Exception:
            return n

    def _page_kv_get(key: str, default=None):
        """
        Compat: algunas versiones de Flet no incluyen page.client_storage.
        Guardamos/accedemos a valores de UI en un atributo del Page como fallback.
        """
        try:
            cs = getattr(page, "client_storage", None)
            if cs is not None and hasattr(cs, "get"):
                v = cs.get(key)
                return default if v is None else v
        except Exception:
            pass
        return getattr(page, f"_kv_{key}", default)

    def _page_kv_set(key: str, value):
        try:
            cs = getattr(page, "client_storage", None)
            if cs is not None and hasattr(cs, "set"):
                cs.set(key, value)
                return
        except Exception:
            pass
        setattr(page, f"_kv_{key}", value)

    def _show_dialog(dlg: ft.AlertDialog):
        try:
            if hasattr(page, "overlay") and dlg not in page.overlay:
                page.overlay.append(dlg)
        except Exception:
            pass
        page.dialog = dlg
        dlg.open = True
        page.update()

    def _close_dialog(dlg: ft.AlertDialog):
        dlg.open = False
        if hasattr(page, "dialog") and page.dialog == dlg:
            page.dialog = None
        page.update()

    def _nombre_dia(d: date) -> str:
        dias = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]
        return dias[d.weekday()]

    def _nombre_mes(d: date) -> str:
        meses = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]
        return meses[d.month - 1]

    def build_timeline_from_keys(keys: list[str]):
        timeline.controls.clear()

        accent_bg = _page_kv_get("accent_bg")
        accent_deep = _page_kv_get("accent_deep")

        def chip(key: str, label_top: str, label_mid: str, label_bottom: str):
            is_selected = selected_day_key["value"] == key
            timeline.controls.append(
                ft.Container(
                    width=z(90, 60),
                    padding=10,
                    border_radius=14,
                    bgcolor=(accent_bg or "blue900") if is_selected else "white10",
                    border=ft.Border.all(1, "blue300" if is_selected else "white24"),
                    on_click=lambda _e, _k=key: on_timeline_select(_k),
                    content=ft.Column(
                        [
                            ft.Text(label_top, size=11, color="white70"),
                            ft.Text(label_mid, size=z(20, 12), weight="bold"),
                            ft.Text(label_bottom, size=11, color="white70"),
                        ],
                        spacing=2,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                )
            )

        # Se genera sin límite: solo los días presentes en tus tareas (y "Sin fecha")
        for key in keys:
            if key == "__SIN_FECHA__":
                chip(key, "Sin", "Fecha", "")
                continue
            try:
                d = datetime.strptime(key, "%Y-%m-%d").date()
                chip(key, _nombre_dia(d), str(d.day), _nombre_mes(d))
            except Exception:
                chip(key, "", key, "")

        timeline.update()

    def _scroll_to_day_key(key: str):
        target = f"day:{key}"
        # Scrollear horizontalmente la fila de días.
        try:
            vista_dias.scroll_to(key=target, duration=350, alignment=ft.ScrollAlignment.CENTER)
            return
        except Exception:
            pass
        try:
            vista_dias.scroll_to(key=target, duration=350)
            return
        except Exception:
            pass

    def on_timeline_select(key: str):
        selected_day_key["value"] = key
        cargar_tareas()
        _scroll_to_day_key(key)

    def on_zoom(delta: float):
        # Permitir alejar más que antes (para ver más contenido).
        zoom["value"] = max(0.4, min(1.8, float(zoom["value"]) + delta))
        cargar_tareas()

    btn_zoom_out = ft.IconButton(icon=ft.Icons.ZOOM_OUT, tooltip="Alejar", on_click=lambda _e: on_zoom(-0.1))
    btn_zoom_in = ft.IconButton(icon=ft.Icons.ZOOM_IN, tooltip="Acercar", on_click=lambda _e: on_zoom(+0.1))

    # Campos del formulario de entrada
    # Nota: controlamos qué aparece en el diálogo por "incluir / no incluir" controles,
    # no por `visible=False`, porque si no al cambiar de categoría se quedan ocultos.
    input_titulo = ft.TextField(label="Asunto", border_color="blue", visible=True)
    input_descripcion = ft.TextField(label="Notas adicionales - Detalles", multiline=True, visible=True)

    # Fecha límite con calendario (DatePicker)
    input_fecha = ft.TextField(
        label="Fecha Límite",
        hint_text="Selecciona una fecha",
        read_only=True,
    )
    # OJO: este campo vive dentro de `fecha_row`; se controla la visibilidad con `fecha_row.visible`
    input_fecha.visible = True

    # NUEVO: Campo para la materia (Solo para Universidad)===========================0
    input_materia = ft.TextField(
        label="Ingrese el nombre de la Materia",
        hint_text="Ej: Programación, Cálculo...",
        visible=False, # Oculto al inicio
        border_color="orange"
    )

    def _set_fecha(value):
        if value is None:
            input_fecha.value = ""
            page.update()
            return
        try:
            # value puede venir como datetime/date según plataforma
            input_fecha.value = value.strftime("%Y-%m-%d")
        except Exception:
            input_fecha.value = str(value)
        page.update()

    def on_fecha_change(e):
        # e.control.value suele ser datetime/date
        _set_fecha(getattr(e.control, "value", None))

    date_picker = ft.DatePicker(on_change=on_fecha_change)

    def abrir_calendario(e):
        # Compatibilidad: overlay + open flag
        try:
            if hasattr(page, "overlay") and date_picker not in page.overlay:
                page.overlay.append(date_picker)
        except Exception:
            pass
        try:
            # Si hay fecha ya elegida, abrir el calendario ahí
            if input_fecha.value:
                date_picker.value = datetime.strptime(input_fecha.value, "%Y-%m-%d")
        except Exception:
            pass
        date_picker.open = True
        page.update()

    btn_calendario = ft.IconButton(icon=ft.Icons.CALENDAR_MONTH, tooltip="Elegir fecha", on_click=abrir_calendario)
    fecha_row = ft.Row([input_fecha, btn_calendario], alignment=ft.MainAxisAlignment.SPACE_BETWEEN, visible=True)
    # Categorías fijas (con opción para agregar una nueva)
    CATEGORIAS_FIJAS = ["UNIVERSIDAD", "ASUNTOS PERSONALES", "TRABAJO"]
    # En algunos entornos, el Dropdown dentro de AlertDialog no permite seleccionar bien.
    # Usamos RadioGroup para que la selección sea siempre "tocable".
    categoria_value = {"value": None}
    categoria_radio = ft.RadioGroup(content=ft.Column(spacing=4))

    def _refresh_categoria_options(select_value: str | None = None):
        opts: list[ft.Control] = []
        for c in CATEGORIAS_FIJAS:
            opts.append(ft.Radio(value=c, label=c))

        # Cargar categorías personalizadas desde DB
        try:
            proyectos = db.obtener_proyectos()
            for _pid, nombre in proyectos:
                n = (nombre or "").strip()
                if not n:
                    continue
                up = n.upper()
                if up in set(CATEGORIAS_FIJAS):
                    continue
                if up.startswith("UNI:"):
                    continue
                opts.append(ft.Radio(value=n, label=n))
        except Exception:
            pass

        categoria_radio.content.controls = opts + [
            ft.Divider(height=8, color="white10"),
            ft.Radio(value="__ADD__", label="AGREGAR UNA NUEVA CATEGORIA"),
        ]

        if select_value is not None:
            categoria_radio.value = select_value
            categoria_value["value"] = select_value
        try:
            categoria_radio.update()
        except Exception:
            pass
    input_nueva_categoria = ft.TextField(
        label="Nueva categoría",
        hint_text="Escribe el nombre y guarda",
        visible=False,
    )
    
    prioridad = ft.Dropdown(
        label="Prioridad",
        options=[ft.dropdown.Option("Alta"), ft.dropdown.Option("Media"), ft.dropdown.Option("Baja")]
    )
    prioridad.visible = True
    # Estado simple para edición
    tarea_editando_id = {"value": None}

    def _opt(v: str) -> ft.dropdown.Option:
        # En Flet 0.84, es más robusto usar key+text explícitos.
        return ft.dropdown.Option(key=v, text=v)

    # Declaración temprana para poder asignar on_change en el constructor (más fiable en 0.84)
    filtro_dropdown: ft.Dropdown | None = None
    filtro_materia_dropdown: ft.Dropdown | None = None

    def on_filtro_change(e):
        # En algunos entornos el evento llega, pero el dict no se actualiza si se lee otro control.
        current_filter["value"] = (getattr(e.control, "value", None) or "TODAS")
        # Evita que quede "fijado" un día anterior al filtrar
        selected_day_key["value"] = None
        #region agent log
        _dlog("FILTRO", "on_filtro_change", {"value": current_filter["value"]})
        #endregion agent log
        # Si se cambia a otra categoría, reiniciar materia
        if (current_filter["value"] or "TODAS").strip().upper() != "UNIVERSIDAD":
            current_subject_filter["value"] = "TODAS"
            if filtro_materia_dropdown is not None:
                filtro_materia_dropdown.value = "TODAS"
        cargar_tareas()

    def on_filtro_materia_change(e):
        current_subject_filter["value"] = (getattr(e.control, "value", None) or "TODAS")
        cargar_tareas()

    # Filtro de categorías en pantalla principal
    filtro_dropdown = ft.Dropdown(
        label="Filtrar",
        value="TODAS",
        options=[_opt("TODAS")] + [_opt(c) for c in CATEGORIAS_FIJAS],
        width=220,
    )
    filtro_dropdown.on_change = on_filtro_change

    # Filtro de materias (solo aplica a Universidad: categorías "UNI: <MATERIA>")
    filtro_materia_dropdown = ft.Dropdown(
        label="Materia",
        value="TODAS",
        options=[_opt("TODAS")],
        width=220,
        visible=False,
    )
    filtro_materia_dropdown.on_change = on_filtro_materia_change

    # Referencias de UI que deben reaccionar al tema
    header_icon = ft.Icon(ft.Icons.PLAYLIST_ADD_CHECK, size=40, color=_page_kv_get("accent_text") or "blue")

    def _apply_theme():
        mode = (theme_mode["value"] or "DARK").upper()
        seed = (theme_seed["value"] or "AZUL").upper()

        # Paleta “visible”: la app usa muchos colores fijos (blue900, etc.).
        # Para que el usuario NOTE el cambio, centralizamos un acento por seed.
        if mode == "LIGHT":
            page.theme_mode = ft.ThemeMode.LIGHT
        elif mode == "SYSTEM":
            page.theme_mode = ft.ThemeMode.SYSTEM
        else:
            page.theme_mode = ft.ThemeMode.DARK
    
    # Configurar el color semilla
        seed_map = {
            "AZUL": ft.Colors.BLUE,
            "VERDE": ft.Colors.GREEN,
            "MORADO": ft.Colors.PURPLE,
            "NARANJA": ft.Colors.ORANGE,
            "ROJO": ft.Colors.RED,
            "CIAN": ft.Colors.CYAN,
        }
    
    # 🔥 FIX: Crear y asignar el tema correctamente
        page.theme = ft.Theme(
            color_scheme_seed=seed_map.get(seed, ft.Colors.BLUE),
            visual_density=ft.VisualDensity.COMFORTABLE,
        )
    
        page.dark_theme = ft.Theme(
            color_scheme_seed=seed_map.get(seed, ft.Colors.BLUE),
            visual_density=ft.VisualDensity.COMFORTABLE,
        )

        accent_bg_map = {
            "AZUL": ("blue900", "blue950", "blue400"),
            "VERDE": ("green900", "green950", "green400"),                  
            "MORADO": ("purple900", "purple950", "purple400"),
            "NARANJA": ("orange900", "orange950", "orange400"),
            "ROJO": ("red900", "red950", "red400"),
            "CIAN": ("cyan900", "cyan950", "cyan400"),
        }
        accent_bg, accent_deep, accent_text = accent_bg_map.get(seed, ("blue900", "blue950", "blue400"))

        # Exponer acentos para uso en UI (container/bg/icon) sin reescribir toda la app.
        _page_kv_set("accent_bg", accent_bg)
        _page_kv_set("accent_deep", accent_deep)
        _page_kv_set("accent_text", accent_text)

        # Aplicar acento a elementos visibles (para que el cambio se note)
        try:
            header_icon.color = accent_text
        except Exception:
            pass
        try:
            if getattr(page, "floating_action_button", None) is not None:
                page.floating_action_button.bgcolor = accent_bg
        except Exception:
            pass

        page.update()
        cargar_tareas()

    tema_mode_dropdown: ft.Dropdown | None = None
    tema_color_dropdown: ft.Dropdown | None = None

    def on_tema_mode_change(e):
        theme_mode["value"] = (e.control.value or "DARK")
        #region agent log
        _dlog("TEMA", "on_tema_mode_change", {"value": theme_mode["value"]})
        #endregion agent log
        _apply_theme()

    tema_mode_dropdown = ft.Dropdown(
        width=130,
        value="DARK",
        options=[
            _opt("DARK"),
            _opt("LIGHT"),
            _opt("SYSTEM"),
        ],
    )
    tema_mode_dropdown.on_change = on_tema_mode_change

    def on_tema_color_change(e):
        theme_seed["value"] = (e.control.value or "AZUL")
        #region agent log
        _dlog("TEMA", "on_tema_color_change", {"value": theme_seed["value"]})
        #endregion agent log
        _apply_theme()

    tema_color_dropdown = ft.Dropdown(
        width=120,
        value="AZUL",
        options=[
            _opt("AZUL"),
            _opt("VERDE"),
            _opt("MORADO"),
            _opt("NARANJA"),
            _opt("ROJO"),
            _opt("CIAN"),
        ],
    )
    tema_color_dropdown.on_change = on_tema_color_change

    def _set_form_state_for_categoria(cat: str | None):
        cat = (cat or "").strip()
        #region agent log
        _dlog("H2", "_set_form_state_for_categoria(entry)", {"cat": cat})
        #endregion agent log
        # Mantener el contenido del diálogo estable (más robusto).
        # Solo se ajustan label/visibilidad según la categoría.
        if cat == "UNIVERSIDAD":
            input_titulo.label = "¿Qué hay que hacer?"
            input_materia.visible = True
        else:
            input_titulo.label = "Asunto"
            input_materia.visible = False
        #region agent log
        _dlog("H2", "_set_form_state_for_categoria(exit)", {"cat": cat, "materia_visible": bool(input_materia.visible)})
        #endregion agent log

    def on_categoria_change(e):
        #region agent log
        _dlog("H1", "on_categoria_change(entry)", {"e_is_none": e is None})
        #endregion agent log
        selected = getattr(e.control, "value", None) if e is not None else None
        if selected is None:
            selected = categoria_radio.value

        #region agent log
        _dlog("H1", "on_categoria_change(selected)", {"selected": selected})
        #endregion agent log
        categoria_value["value"] = selected
        if selected == "__ADD__":
            input_nueva_categoria.visible = False
            input_nueva_categoria.value = ""
            abrir_dialogo_nueva_categoria()
            return

        input_nueva_categoria.visible = False
        input_nueva_categoria.value = ""

        _set_form_state_for_categoria(selected)

        # Forzar relayout del AlertDialog tras reemplazar `dialogo.content`
        try:
            dialogo.update()
        except Exception:
            pass
        #region agent log
        _dlog("H3", "on_categoria_change(reopen_done)", {"selected": selected, "dialog_open": bool(getattr(dialogo, "open", False))})
        #endregion agent log
        page.update()

    categoria_radio.on_change = on_categoria_change

    nueva_categoria_input = ft.TextField(label="Nueva categoría", autofocus=True)
    dlg_nueva_categoria = ft.AlertDialog(
        modal=True,
        title=ft.Text("Agregar categoría"),
        content=ft.Column([nueva_categoria_input], tight=True, width=360),
        actions=[],
    )

    # ----- Eliminar categoría -----
    del_categoria_dropdown = ft.Dropdown(label="Categoría a borrar", options=[], width=360)
    dlg_eliminar_categoria = ft.AlertDialog(
        modal=True,
        title=ft.Text("Borrar categoría"),
        content=ft.Column(
            [
                ft.Text("Esto desvincula las tareas de esa categoría (no las borra).", size=12, color="white70"),
                del_categoria_dropdown,
            ],
            tight=True,
            width=380,
        ),
        actions=[],
    )

    def abrir_dialogo_eliminar_categoria():
        # Cargar categorías desde DB para borrar (incluye personalizadas)
        proyectos = db.obtener_proyectos()  # [(id, nombre), ...]
        # No permitir borrar la opción especial
        opts = []
        for pid, nombre in proyectos:
            n = (nombre or "").strip()
            if not n:
                continue
            # Flet 0.84: usar key/text explícitos evita glitches
            opts.append(ft.dropdown.Option(key=str(pid), text=n))
        del_categoria_dropdown.options = opts
        del_categoria_dropdown.value = None

        def _cancel(_e):
            _close_dialog(dlg_eliminar_categoria)

        def _borrar(_e):
            pid = del_categoria_dropdown.value
            if not pid:
                return
            try:
                db.eliminar_proyecto(int(pid))
            except Exception:
                # Fallback: intentar por nombre si vino sin key
                try:
                    db.eliminar_proyecto_por_nombre(str(pid))
                except Exception:
                    pass

            # limpiar selección y refrescar listas
            categoria_radio.value = None
            categoria_value["value"] = None
            _set_form_state_for_categoria(None)
            try:
                if dialogo.content:
                    dialogo.content.update()
            except Exception:
                pass
            _close_dialog(dlg_eliminar_categoria)
            cargar_tareas()
            page.update()

        dlg_eliminar_categoria.actions = [
            ft.TextButton("Cancelar", on_click=_cancel),
            ft.Button("Borrar", on_click=_borrar, bgcolor="red", color="white"),
        ]

        _show_dialog(dlg_eliminar_categoria)

    def abrir_dialogo_nueva_categoria():
        nueva_categoria_input.value = ""

        def _cancel(_e):
            _close_dialog(dlg_nueva_categoria)
            categoria_radio.value = None
            categoria_value["value"] = None
            _set_form_state_for_categoria(None)
            try:
                dialogo.update()
            except Exception:
                pass

        def _guardar(_e):
            nombre = (nueva_categoria_input.value or "").strip()
            if not nombre:
                nueva_categoria_input.error_text = "Escribe un nombre"
                dlg_nueva_categoria.update()
                return
            nueva_categoria_input.error_text = None

            # Persistir categoría inmediatamente en DB
            try:
                db.obtener_o_crear_proyecto_id(nombre)
            except Exception:
                pass

            _refresh_categoria_options(select_value=nombre)
            input_materia.visible = False
            input_nueva_categoria.visible = False
            _close_dialog(dlg_nueva_categoria)
            _set_form_state_for_categoria(nombre)
            dialogo.update()

        dlg_nueva_categoria.actions = [
            ft.TextButton("Cancelar", on_click=_cancel),
            ft.Button("Guardar", on_click=_guardar, bgcolor="blue", color="white"),
        ]

        _show_dialog(dlg_nueva_categoria)

    def cargar_tareas():
        # Línea de tiempo: agrupado por fecha_limite (sin click)
        vista_dias.controls.clear()
        accent_deep = _page_kv_get("accent_deep")
        tareas = db.obtener_tareas()
        total_raw = len(tareas)

        # Normalizar categoría: algunas implementaciones devuelven (proyecto_id) en lugar de (proyecto_nombre).
        # Eso rompe el filtrado (comparación int vs str). Mapeamos id->nombre si aplica.
        proyectos_map: dict[int, str] = {}
        try:
            for pid, nombre in db.obtener_proyectos():
                if pid is None:
                    continue
                proyectos_map[int(pid)] = (nombre or "").strip()
        except Exception:
            proyectos_map = {}

        def tarea_categoria_str(t) -> str:
            raw = t[1]
            if isinstance(raw, int):
                return proyectos_map.get(raw, str(raw))
            try:
                if isinstance(raw, str) and raw.strip().isdigit() and int(raw.strip()) in proyectos_map:
                    return proyectos_map[int(raw.strip())]
            except Exception:
                pass
            return (raw or "").strip()

        # Aplicar filtro por categoría (oculta las demás)
        f = (current_filter["value"] or "TODAS").strip()
        if f != "TODAS":
            if f == "UNIVERSIDAD":
                tareas = [
                    t
                    for t in tareas
                    if tarea_categoria_str(t).upper().startswith("UNI:") or tarea_categoria_str(t).upper() == "UNIVERSIDAD"
                ]
            else:
                fu = f.strip().upper()
                tareas = [t for t in tareas if tarea_categoria_str(t).upper() == fu]
        #region agent log
        _dlog("FILTRO", "cargar_tareas(after_cat_filter)", {"f": f, "raw": total_raw, "after": len(tareas)})
        #endregion agent log

        # Filtro por materia (solo si estamos en UNIVERSIDAD)
        if (current_filter["value"] or "TODAS").strip().upper() == "UNIVERSIDAD":
            subj = (current_subject_filter["value"] or "TODAS").strip()
            if subj != "TODAS":
                uni_key = f"UNI: {subj.upper()}"
                tareas = [t for t in tareas if tarea_categoria_str(t).upper() == uni_key]
                #region agent log
                _dlog("FILTRO", "cargar_tareas(after_subject_filter)", {"subj": subj, "after": len(tareas)})
                #endregion agent log

        # Refrescar opciones del filtro con categorías presentes (sin romper el valor actual)
        cats = sorted({tarea_categoria_str(t) for t in db.obtener_tareas() if tarea_categoria_str(t)})
        filtro_opts = [_opt("TODAS")]
        for base in CATEGORIAS_FIJAS:
            filtro_opts.append(_opt(base))
        for c in cats:
            if c not in set(CATEGORIAS_FIJAS) and not c.upper().startswith("UNI:"):
                filtro_opts.append(_opt(c))
        filtro_dropdown.options = filtro_opts
        # Si el valor actual ya no existe, volver a TODAS
        allowed = {opt.key or opt.text for opt in filtro_dropdown.options}
        if (filtro_dropdown.value or "TODAS") not in allowed:
            filtro_dropdown.value = "TODAS"
            current_filter["value"] = "TODAS"
        try:
            filtro_dropdown.update()
        except Exception:
            pass

        # Refrescar opciones de materias
        materias = sorted(
            {
                (c.split(":", 1)[1] or "").strip().upper()
                for c in cats
                if c.upper().startswith("UNI:")
            }
        )
        filtro_materia_dropdown.options = [_opt("TODAS")] + [_opt(m) for m in materias if m]
        filtro_materia_dropdown.visible = (current_filter["value"] or "TODAS").strip().upper() == "UNIVERSIDAD"
        allowed_m = {opt.key or opt.text for opt in filtro_materia_dropdown.options}
        if (filtro_materia_dropdown.value or "TODAS") not in allowed_m:
            filtro_materia_dropdown.value = "TODAS"
            current_subject_filter["value"] = "TODAS"
        try:
            filtro_materia_dropdown.update()
        except Exception:
            pass

        def key_fecha(t):
            f = (t[4] or "").strip()
            return f if f else "__SIN_FECHA__"

        # Mantener orden de aparición (ya viene ordenado por created_at asc)
        keys: list[str] = []
        grupos: dict[str, list[tuple]] = {}
        for t in tareas:
            k = key_fecha(t)
            if k not in grupos:
                grupos[k] = []
                keys.append(k)
            grupos[k].append(t)
        keys.sort()

        build_timeline_from_keys(keys)

        display_keys = keys
        # Si hay un día seleccionado desde los chips, mostramos solo ese día
        # y lo centramos para no tener que buscar cuando existan muchas tareas.
        sel = selected_day_key["value"]
        if sel is not None and sel in grupos:
            display_keys = [sel]
            vista_dias.alignment = ft.MainAxisAlignment.CENTER
        else:
            vista_dias.alignment = ft.MainAxisAlignment.START

        def ver_detalle(_tarea):
            # _tarea: (id, proyecto_nombre, titulo, descripcion, fecha, prioridad, completada, created_at)
            titulo = _tarea[2] or ""
            categoria = _tarea[1] or ""
            descripcion = _tarea[3] or ""
            fecha = _tarea[4] or "Sin fecha"
            prio = _tarea[5] or "Sin prioridad"
            estado = "Completada" if bool(_tarea[6]) else "Pendiente"
            creado = _tarea[7] or ""

            detalle = ft.AlertDialog(
                title=ft.Text("Detalle de tarea"),
                content=ft.Column(
                    [
                        ft.Text(titulo, weight="bold", size=18),
                        ft.Text(f"Categoría: {categoria}"),
                        ft.Text(f"Prioridad: {prio}"),
                        ft.Text(f"Fecha límite: {fecha}"),
                        ft.Text(f"Estado: {estado}"),
                        ft.Text(f"Creada: {creado}", color="white70", size=12),
                        ft.Divider(height=12, color="white10"),
                        ft.Text("Descripción", weight="bold"),
                        ft.Text(descripcion if descripcion.strip() else "Sin descripción", selectable=True),
                    ],
                    tight=True,
                    spacing=8,
                    width=380,
                ),
                actions=[
                    ft.TextButton("Cerrar", on_click=lambda _e: _close_dialog(detalle)),
                ],
            )
            _show_dialog(detalle)

        def card_tarea(tarea):
            # tarea[4] es la fecha límite
            color_alerta = logic.calcular_semaforo(tarea[4])
            tarea_id = tarea[0]
            completada = bool(tarea[6])
            done_bg = "white10"
            if completada:
                try:
                    done_bg = ft.Colors.with_opacity(0.18, ft.Colors.GREEN)
                except Exception:
                    done_bg = "green900"

            def on_toggle_completada(e, _tarea_id=tarea_id):
                db.set_completada(_tarea_id, bool(e.control.value))
                cargar_tareas()

            def on_eliminar(e, _tarea_id=tarea_id):
                confirm = ft.AlertDialog(
                    title=ft.Text("Confirmar eliminación"),
                    content=ft.Text("¿Estás seguro de eliminar esta tarea?"),
                    actions=[
                        ft.TextButton("Cancelar", on_click=lambda _e: _close_dialog(confirm)),
                        ft.Button(
                            "Eliminar",
                            bgcolor="red",
                            color="white",
                            on_click=lambda _e: (
                                db.eliminar_tarea(_tarea_id),
                                _close_dialog(confirm),
                                cargar_tareas(),
                            ),
                        ),
                    ],
                )
                _show_dialog(confirm)

            def on_editar(e, _tarea=tarea):
                tarea_editando_id["value"] = _tarea[0]
                input_titulo.value = _tarea[2] or ""
                input_descripcion.value = _tarea[3] or ""
                input_fecha.value = _tarea[4] or ""
                prioridad.value = _tarea[5] or None
                input_nueva_categoria.value = ""
                input_materia.value = ""
                input_materia.visible = False

                # Preselecciona la categoría por nombre
                cat_raw = (_tarea[1] or "").strip()
                cat_up = cat_raw.upper()
                if cat_up.startswith("UNI:"):
                    _refresh_categoria_options(select_value="UNIVERSIDAD")
                    categoria_radio.value = "UNIVERSIDAD"
                    categoria_value["value"] = "UNIVERSIDAD"
                    input_materia.visible = True
                    input_materia.value = cat_raw.split(":", 1)[1].strip()
                elif cat_up in CATEGORIAS_FIJAS:
                    _refresh_categoria_options(select_value=cat_up)
                    categoria_radio.value = cat_up
                    categoria_value["value"] = cat_up
                elif cat_raw:
                    _refresh_categoria_options(select_value=cat_raw)
                    categoria_radio.value = cat_raw
                    categoria_value["value"] = cat_raw

                on_categoria_change(None)
                abrir_dialogo(None, titulo="Editar tarea")

            return ft.Container(
                on_click=lambda e, _t=tarea: ver_detalle(_t),
                bgcolor=done_bg,
                border_radius=15,
                border=ft.Border.all(
                    1, color_alerta if color_alerta and color_alerta != "white10" else "white24"
                ),
                content=ft.Column(
                    [
                        ft.Container(
                            padding=ft.Padding.only(left=15, right=15, top=12),
                            content=ft.Row(
                                [
                                    ft.Icon(ft.Icons.LABEL_IMPORTANT, color=color_alerta),
                                    ft.Column(
                                        [
                                            ft.Text(
                                                tarea[2] or "",
                                                weight="bold",
                                                size=z(18, 12),
                                                color="white70" if completada else None,
                                                style=ft.TextStyle(decoration=ft.TextDecoration.LINE_THROUGH)
                                                if completada
                                                else None,
                                                max_lines=2,
                                            ),
                                            ft.Text(
                                                f"{tarea_categoria_str(tarea)} • {tarea[5]}",
                                                size=12,
                                                max_lines=2,
                                            ),
                                        ],
                                        spacing=2,
                                        expand=True,
                                    ),
                                ],
                                spacing=10,
                                alignment=ft.MainAxisAlignment.START,
                            ),
                        ),
                        ft.Container(
                            padding=ft.Padding.only(left=15, right=15, bottom=15),
                            expand=True,
                            content=ft.Column(
                                [
                                    ft.Text(
                                        tarea[3] or "",
                                        italic=True,
                                        color="white70",
                                        max_lines=6,
                                    ),
                                    ft.Container(expand=True),
                                    ft.Row(
                                        [
                                            ft.Icon(ft.Icons.CALENDAR_MONTH, size=14, color="blue400"),
                                            ft.Text(
                                                f"Entrega: {tarea[4] or 'Sin fecha'}",
                                                size=12,
                                                color="blue400",
                                                max_lines=2,
                                            ),
                                        ],
                                        spacing=6,
                                        alignment=ft.MainAxisAlignment.START,
                                    ),
                                ],
                                spacing=10,
                                expand=True,
                            ),
                        ),
                        ft.Container(
                            padding=ft.Padding.only(left=10, right=10, bottom=4),
                            content=ft.Row(
                                controls=[
                                    ft.Checkbox(value=completada, on_change=on_toggle_completada),
                                    ft.Text("Realizada", size=12, color="white70"),
                                    ft.Container(expand=True),
                                    ft.IconButton(
                                        icon=ft.Icons.EDIT,
                                        tooltip="Editar",
                                        icon_size=18,
                                        on_click=on_editar,
                                    ),
                                    ft.IconButton(
                                        icon=ft.Icons.DELETE,
                                        tooltip="Eliminar",
                                        icon_size=18,
                                        on_click=on_eliminar,
                                    ),
                                ],
                                alignment=ft.MainAxisAlignment.END,
                                spacing=2,
                            ),
                        ),
                    ],
                    spacing=0,
                    expand=True,
                ),
            )

        def header_dia(key: str):
            if key == "__SIN_FECHA__":
                top, mid, bot = "Sin", "Fecha", ""
            else:
                try:
                    d = datetime.strptime(key, "%Y-%m-%d").date()
                    top, mid, bot = _nombre_dia(d), str(d.day), _nombre_mes(d)
                except Exception:
                    top, mid, bot = "", key, ""

            return ft.Container(
                padding=ft.Padding.only(bottom=20),
                content=ft.Row(
                    [
                        ft.Text(top, size=z(20, 12), color="blue", weight="bold"),
                        ft.Text(mid, size=z(32, 18), weight="bold"),
                        ft.Text(bot, size=z(20, 12), color="white70"),
                    ],
                    spacing=10,
                ),
            )

        # Construir secciones por día
        for k in display_keys:
            # Creamos la columna del día con su encabezado (LUN 21 ABR) y sus tareas
            columna_del_dia = ft.Column(
                spacing=15,
                controls=[header_dia(k)] + [card_tarea(t) for t in grupos[k]],
                width=z(250, 170),  # Esto le da el ancho a cada día
                expand=True,
                scroll=ft.ScrollMode.AUTO,
            )
            
            # Aquí agregamos la RAYA VERTICAL divisoria que pediste
            vista_dias.controls.append(
                ft.Container(
                    key=f"day:{k}",
                    bgcolor=(accent_deep or "blue950") if selected_day_key["value"] == k else None,
                    content=columna_del_dia,
                    padding=ft.Padding.only(left=15, right=15),
                    border=ft.Border.only(right=ft.BorderSide(1, "white24")),
                )
            )

        page.update()

    def guardar_tarea(e):
        #region agent log
        _dlog(
            "H4",
            "guardar_tarea(entry)",
            {
                "cat": (categoria_value["value"] or ""),
                "has_titulo": bool(input_titulo.value),
                "fecha": (input_fecha.value or ""),
                "prio": (prioridad.value or ""),
            },
        )
        #endregion agent log
        # Valida y guarda la tarea
        if not input_titulo.value:
            input_titulo.error_text = "Dato necesario"
            page.update()
            return
        input_titulo.error_text = None

        # Resolver categoría -> proyecto_id
        cat = (categoria_value["value"] or "").strip()
        if cat == "__ADD__":
            cat = ""

        elif cat == "UNIVERSIDAD" and input_materia.value:
            cat = f"UNI: {input_materia.value.upper()}"

        if not cat:
            dialogo.title = ft.Text("Nueva Tarea (elige una categoría)")
            page.update()
            return
        dialogo.title = ft.Text("Nueva Tarea ")
        proyecto_id = db.obtener_o_crear_proyecto_id(cat)

        if tarea_editando_id["value"] is None:
            db.insertar_tarea(
                proyecto_id,
                input_titulo.value,
                input_descripcion.value,
                input_fecha.value,
                prioridad.value,
            )
        else:
            db.actualizar_tarea(
                tarea_editando_id["value"],
                proyecto_id,
                input_titulo.value,
                input_descripcion.value,
                input_fecha.value,
                prioridad.value,
            )
        #region agent log
        _dlog("H4", "guardar_tarea(db_ok)", {"edit_id": tarea_editando_id["value"], "proyecto_id": proyecto_id})
        #endregion agent log
        cerrar_dialogo()
        tarea_editando_id["value"] = None
        input_titulo.value = "" # Limpiar campos
        input_descripcion.value = ""
        input_fecha.value = ""
        prioridad.value = None
        input_nueva_categoria.value = ""
        input_materia.value = ""
        input_materia.visible = False
        cargar_tareas()
        page.update()

    # Componente de Ventana Emergente
    btn_borrar_categoria = ft.IconButton(
        icon=ft.Icons.DELETE_OUTLINE,
        tooltip="Borrar categoría",
        on_click=lambda _e: abrir_dialogo_eliminar_categoria(),
    )
    categoria_row = ft.Row(
        [
            ft.Text("Categoría", weight="bold"),
            btn_borrar_categoria,
        ],
        spacing=10,
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
    )

    form_column = ft.Column(
        [
            categoria_row,
            categoria_radio,
            input_materia,
            input_titulo,
            input_descripcion,
            fecha_row,
            prioridad,
        ],
        tight=False,
        spacing=10,
        scroll=ft.ScrollMode.AUTO,
        width=380,
    )

    dialogo = ft.AlertDialog(
        modal=True,
        title=ft.Text("Nueva Tarea"),
        content=ft.Container(
            content=form_column,
            width=390,
        ),
        actions=[
            ft.TextButton("Cancelar", on_click=lambda _: cerrar_dialogo()),
            ft.Button("Guardar", on_click=guardar_tarea, bgcolor="blue", color="white")
        ]
    )

    def cerrar_dialogo():
        # Cierre compatible entre versiones
        dialogo.open = False
        tarea_editando_id["value"] = None
        if hasattr(page, "dialog") and page.dialog == dialogo:
            page.dialog = None
        page.update()

    def abrir_dialogo(e, titulo="Nueva Tarea"):
        dialogo.title = ft.Text(titulo)

        _refresh_categoria_options(select_value=None)
        # Estado inicial: si no estamos editando, limpiar y pedir categoría
        if tarea_editando_id["value"] is None:
            categoria_radio.value = None
            categoria_value["value"] = None
            input_materia.value = ""
            input_titulo.value = ""
            input_descripcion.value = ""
            input_fecha.value = ""
            prioridad.value = None
            _set_form_state_for_categoria(None)

        try:
            dialogo.update()
        except Exception:
            pass
        #region agent log
        _dlog("H1", "abrir_dialogo", {"titulo": titulo, "cat_value": categoria_value["value"]})
        #endregion agent log
        # Apertura compatible entre versiones (overlay + open flag)
        try:
            if hasattr(page, "overlay") and dialogo not in page.overlay:
                page.overlay.append(dialogo)
        except Exception:
            pass
        page.dialog = dialogo
        dialogo.open = True
        page.update()

    # Botón flotante para añadir tareas
    page.floating_action_button = ft.FloatingActionButton(
        icon=ft.Icons.ADD_TASK,
        on_click=abrir_dialogo,
        bgcolor="blue"
    )

    # Montaje de la vista principal
    header = ft.Container(
        content=ft.Row(
            [
                header_icon,
                ft.Text("Asuntos Pendientes", size=28, weight="bold"),
                ft.Container(expand=True),
                filtro_dropdown,
                filtro_materia_dropdown,
                tema_mode_dropdown,
                tema_color_dropdown,
                btn_zoom_out,
                btn_zoom_in,
            ],
            alignment=ft.MainAxisAlignment.START,
        )
    )

    root = ft.Column(
        expand=True,
        spacing=10,
        controls=[
            header,
            ft.Divider(height=12, color="white10"),
            tareas_area,
            ft.Divider(height=12, color="white10"),
            timeline,
        ],
    )

    page.add(root)

    _apply_theme()
    cargar_tareas()

ft.run(main)