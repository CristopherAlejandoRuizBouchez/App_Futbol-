from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
import database
from datetime import datetime, timedelta
import sqlite3

app = Flask(__name__)
database.inicializar_bd()

# LLAVE SECRETA: Obligatoria para que Flask encripte las sesiones
app.secret_key = 'tu_super_llave_secreta_aqui_cambiala_despues'

# --- DECORADOR DE SEGURIDAD (El Cadenero con Piloto Automático) ---
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'usuario_id' not in session:
            return redirect(url_for('login'))
        
        conexion = database.conectar()
        # Traemos el estado y la fecha de vencimiento
        usuario = conexion.execute('SELECT estado_pago, fecha_vencimiento FROM usuarios WHERE id = ?', (session['usuario_id'],)).fetchone()
        
        # 1. VERIFICACIÓN AUTOMÁTICA DE FECHA (El robot que trabaja por ti)
        if usuario and usuario['fecha_vencimiento']:
            hoy = datetime.now().strftime('%Y-%m-%d')
            # Si hoy es mayor a su fecha de vencimiento y sigue activo...
            if hoy > usuario['fecha_vencimiento'] and usuario['estado_pago'] == 'Activo':
                # ¡Zaz! Lo suspendemos automáticamente en la base de datos
                conexion.execute('UPDATE usuarios SET estado_pago = ? WHERE id = ?', ('Suspendido', session['usuario_id']))
                conexion.commit()
                conexion.close()
                return redirect(url_for('suscripcion'))

        conexion.close()

        # 2. Si ya estaba suspendido (o si lo suspendiste tú manualmente), lo rebotamos
        if usuario and usuario['estado_pago'] == 'Suspendido':
            return redirect(url_for('suscripcion'))
            
        return f(*args, **kwargs)
    return decorated_function

# --- RUTA DE COBRO (A donde mandamos a los deudores) ---
@app.route('/suscripcion')
def suscripcion():
    if 'usuario_id' not in session:
        return redirect(url_for('login'))
        
    conexion = database.conectar()
    usuario = conexion.execute('SELECT estado_pago FROM usuarios WHERE id = ?', (session['usuario_id'],)).fetchone()
    conexion.close()
    
    if usuario and usuario['estado_pago'] == 'Activo':
        return redirect(url_for('torneos')) 
        
    return render_template('suscripcion.html')

@app.route('/')
@login_required
def index():
    return render_template('index.html')

# --- RUTAS DE TORNEOS Y CAMPOS ---
@app.route('/torneos')
@login_required
def torneos():
    usuario_id = session['usuario_id']
    conexion = database.conectar()
    
    torneos_db = conexion.execute('''
        SELECT t.id, t.nombre, t.categoria, c.nombre as nombre_campo 
        FROM torneos t 
        LEFT JOIN campos c ON t.campo_id = c.id
        WHERE t.usuario_id = ?
    ''', (usuario_id,)).fetchall()
    
    campos_db = conexion.execute('SELECT * FROM campos WHERE usuario_id = ?', (usuario_id,)).fetchall()
    conexion.close()
    
    return render_template('torneos.html', torneos=torneos_db, campos=campos_db)

@app.route('/agregar_campo', methods=['POST'])
@login_required
def agregar_campo():
    usuario_id = session['usuario_id']
    nombre = request.form['nombre_campo']
    conexion = database.conectar()
    conexion.execute('INSERT INTO campos (nombre, usuario_id) VALUES (?, ?)', (nombre, usuario_id))
    conexion.commit()
    conexion.close()
    return redirect(url_for('torneos'))

@app.route('/agregar_torneo', methods=['POST'])
@login_required
def agregar_torneo():
    usuario_id = session['usuario_id']
    nombre = request.form['nombre_torneo']
    categoria = request.form['categoria']
    campo_id = request.form['campo_id']
    
    dias_activos = request.form.getlist('dias_activos')
    horarios_list = []
    for dia in dias_activos:
        h_ini = request.form.get(f'hora_inicio_{dia}')
        h_fin = request.form.get(f'hora_fin_{dia}')
        if h_ini and h_fin:
            horarios_list.append(f"{dia}|{h_ini}|{h_fin}")
            
    dias_juego_str = ",".join(horarios_list) 
    duracion_partido = request.form['duracion_partido']
    duracion_meses = request.form['duracion_meses']
    
    conexion = database.conectar()
    conexion.execute('''
        INSERT INTO torneos (nombre, categoria, campo_id, dias_juego, duracion_partido, duracion_meses, usuario_id)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', (nombre, categoria, campo_id, dias_juego_str, duracion_partido, duracion_meses, usuario_id))
    conexion.commit()
    conexion.close()
    return redirect(url_for('torneos'))

@app.route('/eliminar_torneo/<int:id>')
@login_required
def eliminar_torneo(id):
    usuario_id = session['usuario_id']
    conexion = database.conectar()
    conexion.execute('DELETE FROM equipos WHERE torneo_id IN (SELECT id FROM torneos WHERE id = ? AND usuario_id = ?)', (id, usuario_id))
    conexion.execute('DELETE FROM torneos WHERE id = ? AND usuario_id = ?', (id, usuario_id))
    conexion.commit()
    conexion.close()
    return redirect(url_for('torneos'))

# --- RUTAS DE EQUIPOS ---
@app.route('/equipos')
@login_required
def equipos():
    usuario_id = session['usuario_id']
    conexion = database.conectar()
    
    equipos_db = conexion.execute('''
        SELECT e.id, e.nombre, e.delegado, t.nombre as nombre_torneo 
        FROM equipos e
        JOIN torneos t ON e.torneo_id = t.id
        WHERE t.usuario_id = ?
    ''', (usuario_id,)).fetchall()
    
    torneos_db = conexion.execute('SELECT id, nombre FROM torneos WHERE usuario_id = ?', (usuario_id,)).fetchall()
    conexion.close()
    return render_template('equipos.html', equipos=equipos_db, torneos=torneos_db)

@app.route('/agregar_equipo', methods=['POST'])
@login_required
def agregar_equipo():
    nombre = request.form['nombre_equipo']
    delegado = request.form['delegado']
    torneo_id = request.form['torneo_id']
    conexion = database.conectar()
    conexion.execute('INSERT INTO equipos (nombre, delegado, torneo_id) VALUES (?, ?, ?)', (nombre, delegado, torneo_id))
    conexion.commit()
    conexion.close()
    return redirect(url_for('equipos'))

@app.route('/eliminar_equipo/<int:id>')
@login_required
def eliminar_equipo(id):
    usuario_id = session['usuario_id']
    conexion = database.conectar()
    conexion.execute('''
        DELETE FROM equipos WHERE id = ? AND torneo_id IN 
        (SELECT id FROM torneos WHERE usuario_id = ?)
    ''', (id, usuario_id))
    conexion.commit()
    conexion.close()
    return redirect(url_for('equipos'))

# --- RUTAS DE ROLES ---
@app.route('/roles')
@login_required
def roles():
    usuario_id = session['usuario_id']
    error = request.args.get('error')
    conexion = database.conectar()
    
    torneos_db = conexion.execute('SELECT id, nombre FROM torneos WHERE usuario_id = ?', (usuario_id,)).fetchall()
    
    partidos_db = conexion.execute('''
        SELECT p.id, t.nombre as torneo, c.nombre as campo, p.jornada, 
               el.nombre as local, ev.nombre as visitante, 
               p.fecha, p.hora, p.estado, p.goles_local, p.goles_visitante,
               t.id as torneo_id
        FROM partidos p
        JOIN torneos t ON p.torneo_id = t.id
        LEFT JOIN campos c ON p.campo_id = c.id
        JOIN equipos el ON p.equipo_local_id = el.id
        JOIN equipos ev ON p.equipo_visitante_id = ev.id
        WHERE t.usuario_id = ?
        ORDER BY t.nombre, p.jornada, p.fecha, p.hora
    ''', (usuario_id,)).fetchall()
    
    conexion.close()

    partidos_agrupados = {}
    for p in partidos_db:
        torneo_nombre = p['torneo']
        jornada_num = p['jornada']
        if torneo_nombre not in partidos_agrupados:
            partidos_agrupados[torneo_nombre] = {}
        if jornada_num not in partidos_agrupados[torneo_nombre]:
            partidos_agrupados[torneo_nombre][jornada_num] = []
        partidos_agrupados[torneo_nombre][jornada_num].append(p)

    return render_template('roles.html', torneos=torneos_db, partidos_agrupados=partidos_agrupados, error=error)

@app.route('/generar_rol', methods=['POST'])
@login_required
def generar_rol():
    usuario_id = session['usuario_id']
    torneo_id = request.form['torneo_id']
    conexion = database.conectar()
    
    torneo = conexion.execute('SELECT * FROM torneos WHERE id = ? AND usuario_id = ?', (torneo_id, usuario_id)).fetchone()
    if not torneo:
        conexion.close()
        return redirect(url_for('roles', error="Acceso denegado a este torneo."))

    conexion.execute('DELETE FROM partidos WHERE torneo_id = ?', (torneo_id,))
    
    campo_id = torneo['campo_id']
    duracion = int(torneo['duracion_partido'])
    
    config_dias = {}
    if torneo['dias_juego']:
        for config in torneo['dias_juego'].split(','):
            partes = config.split('|')
            if len(partes) == 3:
                config_dias[partes[0]] = {
                    'inicio': datetime.strptime(partes[1], '%H:%M'),
                    'fin': datetime.strptime(partes[2], '%H:%M')
                }
                
    if not config_dias:
        conexion.close()
        return redirect(url_for('roles', error="¡Error! El torneo no tiene días/horarios asignados. Bórralo y créalo de nuevo."))

    minutos_disponibles_semana = sum([(c['fin'] - c['inicio']).seconds / 60 for c in config_dias.values()])
    mapa_dias = {0: "Lunes", 1: "Martes", 2: "Miércoles", 3: "Jueves", 4: "Viernes", 5: "Sábado", 6: "Domingo"}
    equipos = [dict(row) for row in conexion.execute('SELECT id FROM equipos WHERE torneo_id = ?', (torneo_id,)).fetchall()]
    
    if len(equipos) < 2:
        conexion.close()
        return redirect(url_for('roles', error="Se necesitan al menos 2 equipos para generar un rol."))

    partidos_por_jornada = len(equipos) // 2
    minutos_necesarios_semana = partidos_por_jornada * duracion
    
    if minutos_necesarios_semana > minutos_disponibles_semana:
        conexion.close()
        return redirect(url_for('roles', error=f"¡Faltan horas! La jornada necesita {minutos_necesarios_semana} min, pero solo configuraste {minutos_disponibles_semana} min a la semana."))

    if len(equipos) % 2 != 0:
        equipos.append({'id': None}) 

    jornadas_list = []
    total_equipos = len(equipos)
    
    for jornada in range(total_equipos - 1):
        partidos_jornada = [(equipos[i]['id'], equipos[total_equipos - 1 - i]['id']) for i in range(total_equipos // 2)]
        jornadas_list.append(partidos_jornada)
        equipos.insert(1, equipos.pop())

    tiempo_reloj = datetime.now()
    while mapa_dias[tiempo_reloj.weekday()] not in config_dias:
        tiempo_reloj += timedelta(days=1)
    dia_actual = mapa_dias[tiempo_reloj.weekday()]
    tiempo_reloj = datetime.combine(tiempo_reloj.date(), config_dias[dia_actual]['inicio'].time())

    for num_jornada, jornada_partidos in enumerate(jornadas_list, start=1):
        inicio_de_esta_jornada = tiempo_reloj.date()
        max_fecha_usada = inicio_de_esta_jornada
        
        for local, visitante in jornada_partidos:
            if local is None or visitante is None:
                fecha_descanso = inicio_de_esta_jornada.strftime('%Y-%m-%d')
                conexion.execute('''
                    INSERT INTO partidos (torneo_id, campo_id, jornada, equipo_local_id, equipo_visitante_id, fecha, hora) 
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                ''', (torneo_id, campo_id, num_jornada, local, visitante, fecha_descanso, "Libre"))
                continue 
            
            asignado = False
            intentos_bucle = 0 
            
            while not asignado:
                intentos_bucle += 1
                if intentos_bucle > 100:
                     conexion.close()
                     return redirect(url_for('roles', error="¡No caben los partidos! El campo está saturado."))

                dia_semana_nombre = mapa_dias[tiempo_reloj.weekday()]
                dia_valido = dia_semana_nombre in config_dias
                
                if dia_valido:
                    hora_fin_dt = config_dias[dia_semana_nombre]['fin']
                    hora_termina_partido = (tiempo_reloj + timedelta(minutes=duracion)).time()
                    dentro_de_horario = hora_termina_partido <= hora_fin_dt.time()
                else:
                    dentro_de_horario = False
                
                if not dia_valido or not dentro_de_horario:
                    tiempo_reloj += timedelta(days=1)
                    while mapa_dias[tiempo_reloj.weekday()] not in config_dias:
                        tiempo_reloj += timedelta(days=1)
                    nuevo_dia = mapa_dias[tiempo_reloj.weekday()]
                    tiempo_reloj = datetime.combine(tiempo_reloj.date(), config_dias[nuevo_dia]['inicio'].time())
                    continue 

                fecha_str_db = tiempo_reloj.strftime('%Y-%m-%d')
                hora_str_db = tiempo_reloj.strftime('%H:%M')
                
                choque = conexion.execute('''
                    SELECT COUNT(*) FROM partidos 
                    WHERE campo_id = ? AND fecha = ? AND hora = ? AND hora != 'Libre'
                ''', (campo_id, fecha_str_db, hora_str_db)).fetchone()[0]
                
                if choque > 0:
                    tiempo_reloj += timedelta(minutes=duracion)
                else:
                    conexion.execute('''
                        INSERT INTO partidos (torneo_id, campo_id, jornada, equipo_local_id, equipo_visitante_id, fecha, hora) 
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                    ''', (torneo_id, campo_id, num_jornada, local, visitante, fecha_str_db, hora_str_db))
                    
                    if tiempo_reloj.date() > max_fecha_usada:
                        max_fecha_usada = tiempo_reloj.date()
                        
                    tiempo_reloj += timedelta(minutes=duracion)
                    asignado = True
                    
        siguiente_inicio = inicio_de_esta_jornada + timedelta(days=7)
        while siguiente_inicio <= max_fecha_usada:
            siguiente_inicio += timedelta(days=7)
            
        tiempo_reloj = datetime.combine(siguiente_inicio, datetime.min.time())
        while mapa_dias[tiempo_reloj.weekday()] not in config_dias:
            tiempo_reloj += timedelta(days=1)
        nuevo_dia = mapa_dias[tiempo_reloj.weekday()]
        tiempo_reloj = datetime.combine(tiempo_reloj.date(), config_dias[nuevo_dia]['inicio'].time())

    conexion.commit()
    conexion.close()
    return redirect(url_for('roles'))

# --- RUTAS PARA REGISTRAR RESULTADOS ---
@app.route('/resultado/<int:id>')
@login_required
def resultado(id):
    conexion = database.conectar()
    partido = conexion.execute('''
        SELECT p.id, t.nombre as torneo, p.jornada, 
               el.id as local_id, ev.id as visitante_id,
               COALESCE(el.nombre, '⚽ DESCANSA') as local, 
               COALESCE(ev.nombre, '⚽ DESCANSA') as visitante, 
               p.goles_local, p.goles_visitante, p.estado
        FROM partidos p
        JOIN torneos t ON p.torneo_id = t.id
        LEFT JOIN equipos el ON p.equipo_local_id = el.id
        LEFT JOIN equipos ev ON p.equipo_visitante_id = ev.id
        WHERE p.id = ?
    ''', (id,)).fetchone()

    jugadores_local = conexion.execute('SELECT id, nombre, numero FROM jugadores WHERE equipo_id = ? ORDER BY CAST(numero AS INTEGER)', (partido['local_id'],)).fetchall()
    jugadores_visitante = conexion.execute('SELECT id, nombre, numero FROM jugadores WHERE equipo_id = ? ORDER BY CAST(numero AS INTEGER)', (partido['visitante_id'],)).fetchall()
    
    goles_registrados = conexion.execute('SELECT jugador_id, cantidad FROM goles WHERE partido_id = ?', (id,)).fetchall()
    dict_goles = {g['jugador_id']: g['cantidad'] for g in goles_registrados}
    conexion.close()
    
    return render_template('resultado.html', partido=dict(partido), jug_local=[dict(r) for r in jugadores_local], jug_vis=[dict(r) for r in jugadores_visitante], goles=dict_goles)

@app.route('/guardar_resultado/<int:id>', methods=['POST'])
@login_required
def guardar_resultado(id):
    goles_local = request.form['goles_local']
    goles_visitante = request.form['goles_visitante']
    estado = 'Finalizado' 

    conexion = database.conectar()
    conexion.execute('UPDATE partidos SET goles_local = ?, goles_visitante = ?, estado = ? WHERE id = ?', (goles_local, goles_visitante, estado, id))
    conexion.execute('DELETE FROM goles WHERE partido_id = ?', (id,))
    
    for key, value in request.form.items():
        if key.startswith('goles_jugador_') and value.strip() != '' and int(value) > 0:
            jugador_id = int(key.replace('goles_jugador_', ''))
            cantidad = int(value)
            conexion.execute('INSERT INTO goles (partido_id, jugador_id, cantidad) VALUES (?, ?, ?)', (id, jugador_id, cantidad))

    conexion.commit()
    conexion.close()
    return redirect(url_for('roles'))

# --- RUTA DE TABLA DE POSICIONES Y GOLEADORES ---
@app.route('/posiciones')
@login_required
def posiciones():
    usuario_id = session['usuario_id'] 
    conexion = database.conectar()
    
    torneos_db = conexion.execute('SELECT id, nombre FROM torneos WHERE usuario_id = ?', (usuario_id,)).fetchall()
    equipos_db = conexion.execute('''
        SELECT e.id, e.nombre, e.torneo_id 
        FROM equipos e
        JOIN torneos t ON e.torneo_id = t.id
        WHERE t.usuario_id = ?
    ''', (usuario_id,)).fetchall()
    
    tablas_por_torneo = {}
    for t in torneos_db:
        tablas_por_torneo[t['nombre']] = {} 
        
    for e in equipos_db:
        torneo_nombre = next((t['nombre'] for t in torneos_db if t['id'] == e['torneo_id']), "Sin Torneo")
        if torneo_nombre not in tablas_por_torneo:
            tablas_por_torneo[torneo_nombre] = {}
            
        tablas_por_torneo[torneo_nombre][e['id']] = {
            'equipo': e['nombre'], 'PJ': 0, 'PG': 0, 'PE': 0, 'PP': 0, 'GF': 0, 'GC': 0, 'DIF': 0, 'PTS': 0
        }
        
    partidos = conexion.execute('''
        SELECT p.torneo_id, t.nombre as nombre_torneo, p.equipo_local_id, p.equipo_visitante_id, p.goles_local, p.goles_visitante 
        FROM partidos p
        JOIN torneos t ON p.torneo_id = t.id
        WHERE p.estado = 'Finalizado' AND p.equipo_local_id IS NOT NULL AND p.equipo_visitante_id IS NOT NULL AND t.usuario_id = ?
    ''', (usuario_id,)).fetchall()
    
    for p in partidos:
        torneo_nombre = p['nombre_torneo']
        loc = p['equipo_local_id']
        vis = p['equipo_visitante_id']
        gl = p['goles_local']
        gv = p['goles_visitante']
        
        tabla_torneo = tablas_por_torneo.get(torneo_nombre, {})
        
        if loc in tabla_torneo:
            tabla_torneo[loc]['PJ'] += 1; tabla_torneo[loc]['GF'] += gl; tabla_torneo[loc]['GC'] += gv; tabla_torneo[loc]['DIF'] += (gl - gv)
        if vis in tabla_torneo:
            tabla_torneo[vis]['PJ'] += 1; tabla_torneo[vis]['GF'] += gv; tabla_torneo[vis]['GC'] += gl; tabla_torneo[vis]['DIF'] += (gv - gl)
            
        if gl > gv: 
            if loc in tabla_torneo: tabla_torneo[loc]['PG'] += 1; tabla_torneo[loc]['PTS'] += 3
            if vis in tabla_torneo: tabla_torneo[vis]['PP'] += 1
        elif gl < gv: 
            if vis in tabla_torneo: tabla_torneo[vis]['PG'] += 1; tabla_torneo[vis]['PTS'] += 3
            if loc in tabla_torneo: tabla_torneo[loc]['PP'] += 1
        else: 
            if loc in tabla_torneo: tabla_torneo[loc]['PE'] += 1; tabla_torneo[loc]['PTS'] += 1
            if vis in tabla_torneo: tabla_torneo[vis]['PE'] += 1; tabla_torneo[vis]['PTS'] += 1

    tablas_finales = {}
    for torneo_nombre, equipos_dict in tablas_por_torneo.items():
        lista_equipos = list(equipos_dict.values())
        lista_equipos.sort(key=lambda x: (x['PTS'], x['DIF'], x['GF']), reverse=True)
        if len(lista_equipos) > 0: 
            tablas_finales[torneo_nombre] = lista_equipos

    query_goleadores = conexion.execute('''
        SELECT j.nombre as jugador, e.nombre as equipo, t.nombre as torneo, SUM(g.cantidad) as total_goles
        FROM goles g
        JOIN jugadores j ON g.jugador_id = j.id
        JOIN partidos p ON g.partido_id = p.id
        JOIN equipos e ON j.equipo_id = e.id
        JOIN torneos t ON e.torneo_id = t.id
        WHERE p.estado = 'Finalizado' AND t.usuario_id = ?
        GROUP BY j.id HAVING total_goles > 0 ORDER BY total_goles DESC, j.nombre ASC
    ''', (usuario_id,)).fetchall()

    goleadores_por_torneo = {}
    for g in query_goleadores:
        torneo = g['torneo']
        if torneo not in goleadores_por_torneo:
            goleadores_por_torneo[torneo] = []
        goleadores_por_torneo[torneo].append(dict(g))

    conexion.close()
    return render_template('posiciones.html', tablas=tablas_finales, goleadores=goleadores_por_torneo)

# --- RUTAS DE JUGADORES ---
@app.route('/jugadores')
@login_required
def jugadores():
    usuario_id = session['usuario_id']
    conexion = database.conectar()
    
    jugadores_db = conexion.execute('''
        SELECT j.id, j.nombre, j.numero, e.nombre as nombre_equipo 
        FROM jugadores j
        JOIN equipos e ON j.equipo_id = e.id
        JOIN torneos t ON e.torneo_id = t.id
        WHERE t.usuario_id = ?
    ''', (usuario_id,)).fetchall()
    
    equipos_db = conexion.execute('''
        SELECT e.id, e.nombre, t.nombre as nombre_torneo 
        FROM equipos e
        JOIN torneos t ON e.torneo_id = t.id
        WHERE t.usuario_id = ?
    ''', (usuario_id,)).fetchall()
    
    conexion.close()
    return render_template('jugadores.html', jugadores=jugadores_db, equipos=equipos_db)

@app.route('/agregar_jugador', methods=['POST'])
@login_required
def agregar_jugador():
    nombre = request.form['nombre']
    numero = request.form['numero']
    equipo_id = request.form['equipo_id']
    
    conexion = database.conectar()
    conexion.execute('INSERT INTO jugadores (nombre, numero, equipo_id) VALUES (?, ?, ?)', (nombre, numero, equipo_id))
    conexion.commit()
    conexion.close()
    return redirect(url_for('jugadores'))

@app.route('/eliminar_jugador/<int:id>')
@login_required
def eliminar_jugador(id):
    usuario_id = session['usuario_id']
    conexion = database.conectar()
    conexion.execute('''
        DELETE FROM jugadores WHERE id = ? AND equipo_id IN (
            SELECT e.id FROM equipos e JOIN torneos t ON e.torneo_id = t.id WHERE t.usuario_id = ?
        )
    ''', (id, usuario_id))
    conexion.commit()
    conexion.close()
    return redirect(url_for('jugadores'))

# --- RUTAS PARA EDITAR TORNEOS ---
@app.route('/editar_torneo/<int:id>')
@login_required
def editar_torneo(id):
    usuario_id = session['usuario_id']
    conexion = database.conectar()
    torneo = conexion.execute('SELECT * FROM torneos WHERE id = ? AND usuario_id = ?', (id, usuario_id)).fetchone()
    campos = conexion.execute('SELECT * FROM campos WHERE usuario_id = ?', (usuario_id,)).fetchall()
    conexion.close()

    if not torneo:
        return redirect(url_for('torneos'))

    horarios_guardados = {}
    if torneo['dias_juego']:
        for config in torneo['dias_juego'].split(','):
            partes = config.split('|')
            if len(partes) == 3:
                horarios_guardados[partes[0]] = {'inicio': partes[1], 'fin': partes[2]}

    return render_template('editar_torneo.html', torneo=dict(torneo), campos=campos, horarios=horarios_guardados)

@app.route('/actualizar_torneo/<int:id>', methods=['POST'])
@login_required
def actualizar_torneo(id):
    usuario_id = session['usuario_id']
    nombre = request.form['nombre_torneo']
    categoria = request.form['categoria']
    campo_id = request.form['campo_id']
    duracion_partido = request.form['duracion_partido']
    duracion_meses = request.form['duracion_meses']
    
    dias_activos = request.form.getlist('dias_activos')
    horarios_list = []
    for dia in dias_activos:
        h_ini = request.form.get(f'hora_inicio_{dia}')
        h_fin = request.form.get(f'hora_fin_{dia}')
        if h_ini and h_fin:
            horarios_list.append(f"{dia}|{h_ini}|{h_fin}")
            
    dias_juego_str = ",".join(horarios_list) 
    
    conexion = database.conectar()
    conexion.execute('''
        UPDATE torneos 
        SET nombre = ?, categoria = ?, campo_id = ?, dias_juego = ?, duracion_partido = ?, duracion_meses = ?
        WHERE id = ? AND usuario_id = ?
    ''', (nombre, categoria, campo_id, dias_juego_str, duracion_partido, duracion_meses, id, usuario_id))
    conexion.commit()
    conexion.close()
    return redirect(url_for('torneos'))

# --- RUTAS DE AUTENTICACIÓN Y REGISTRO ---
@app.route('/registro', methods=['GET', 'POST'])
def registro():
    if request.method == 'POST':
        nombre_liga = request.form['nombre_liga']
        email = request.form['email']
        password = request.form['password']
        password_encriptada = generate_password_hash(password)
        
        # Le damos 30 días de prueba desde el día que se registra
        fecha_vencimiento = (datetime.now() + timedelta(days=30)).strftime('%Y-%m-%d')
        
        conexion = database.conectar()
        try:
            conexion.execute('INSERT INTO usuarios (nombre_liga, email, password, fecha_vencimiento) VALUES (?, ?, ?, ?)', 
                             (nombre_liga, email, password_encriptada, fecha_vencimiento))
            conexion.commit()
            flash('¡Registro exitoso! Ahora puedes iniciar sesión.', 'success')
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash('Ese correo ya está registrado. Intenta con otro o inicia sesión.', 'error')
        finally:
            conexion.close()
            
    return render_template('registro.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        
        conexion = database.conectar()
        usuario = conexion.execute('SELECT * FROM usuarios WHERE email = ?', (email,)).fetchone()
        conexion.close()
        
        if usuario and check_password_hash(usuario['password'], password):
            session['usuario_id'] = usuario['id']
            session['nombre_liga'] = usuario['nombre_liga']
            return redirect(url_for('torneos')) 
        else:
            flash('Correo o contraseña incorrectos.', 'error')
            
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear() 
    return redirect(url_for('login'))

# ==========================================
# 🛑 ZONA DE SUPER-ADMINISTRADOR (MODO DIOS)
# ==========================================
@app.route('/admin')
@login_required
def admin():
    # 1. ESTE ES TU CORREO MAESTRO (Cámbialo por el tuyo real)
    correo_jefe = "cristopherruizbouchez@gmail.com" 
    
    conexion = database.conectar()
    usuario_actual = conexion.execute('SELECT email FROM usuarios WHERE id = ?', (session['usuario_id'],)).fetchone()
    
    # 2. Si alguien que no eres tú intenta entrar, lo pateamos
    if usuario_actual['email'] != correo_jefe:
        conexion.close()
        return "🚨 ACCESO DENEGADO: Área restringida solo para el dueño del software."
        
    # 3. Si eres tú, traemos a todos los clientes (¡Ahora incluyendo su fecha de vencimiento!)
    clientes_db = conexion.execute('SELECT id, nombre_liga, email, estado_pago, fecha_vencimiento FROM usuarios').fetchall()
    conexion.close()
    
    return render_template('admin.html', clientes=clientes_db)

@app.route('/toggle_pago/<int:id>')
@login_required
def toggle_pago(id):
    correo_jefe = "cristopherruizbouchez@gmail.com" # PON TU CORREO AQUÍ TAMBIÉN
    
    conexion = database.conectar()
    usuario_actual = conexion.execute('SELECT email FROM usuarios WHERE id = ?', (session['usuario_id'],)).fetchone()
    
    # Verificamos que seas tú quien dio el clic
    if usuario_actual['email'] == correo_jefe:
        cliente = conexion.execute('SELECT estado_pago FROM usuarios WHERE id = ?', (id,)).fetchone()
        
        if cliente['estado_pago'] == 'Activo':
            # Si estaba activo, lo suspendemos (no tocamos la fecha)
            conexion.execute('UPDATE usuarios SET estado_pago = ? WHERE id = ?', ('Suspendido', id))
        else:
            # Si estaba suspendido, lo reactivamos y le sumamos 30 días a partir de HOY
            nueva_fecha = (datetime.now() + timedelta(days=30)).strftime('%Y-%m-%d')
            conexion.execute('UPDATE usuarios SET estado_pago = ?, fecha_vencimiento = ? WHERE id = ?', ('Activo', nueva_fecha, id))
            
        conexion.commit()
        
    conexion.close()
    return redirect(url_for('admin'))

if __name__ == '__main__':
    app.run(debug=True)