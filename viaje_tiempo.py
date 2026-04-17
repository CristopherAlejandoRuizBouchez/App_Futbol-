import sqlite3

# Nos conectamos a la base de datos actual
conexion = sqlite3.connect("torneos_1.db")

# El correo del cliente al que le vamos a vencer la suscripción
correo_cliente = "ux21ii148@ux.edu.mx" # <--- Cambia esto por el correo del cliente de prueba en tu imagen

# Le ponemos una fecha de vencimiento del año 2020 (ya vencida) y nos aseguramos de que esté 'Activo'
conexion.execute('''
    UPDATE usuarios 
    SET fecha_vencimiento = '2020-01-01', estado_pago = 'Activo' 
    WHERE email = ?
''', (correo_cliente,))

conexion.commit()
conexion.close()

print(f" ¡Viaje en el tiempo exitoso! A la cuenta {correo_cliente} se le ha vencido el mes.")