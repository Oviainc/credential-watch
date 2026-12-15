# Credential Watch: Identifiants Fuités Veillés

![Credential Watch](docs/banner.svg)

Una vigilancia de credenciales filtradas y un registro de
persecución de restablecimientos para empresas (idea
n.º 52 del programa de ideas de ingresos de OVIA). Los
buzones de empleados y directivos aparecen en brechas de
terceros y en listas combinadas, las aseguradoras y los
clientes empresariales ahora preguntan cómo se vigilan
las credenciales filtradas, y en la mayoría de las
empresas la respuesta honesta es que nadie las vigila. La
vigilancia conserva cada dirección inscrita en un solo
registro vivo, la compara contra exportaciones de corpus
de brechas, abre un expediente de exposición el día en
que llega una coincidencia, y persigue el
restablecimiento hasta que se confirman tanto un
restablecimiento de contraseña como un segundo factor
nuevo. Los artefactos que el trabajo necesita son un
**registro fechado** por empresa (direcciones bajo
vigilancia, exposiciones abiertas y cerradas,
restablecimientos confirmados, días que cada exposición
permaneció abierta, direcciones de exempleados aún en
circulación) y un **borrador de lista de persecución de
restablecimientos**, una entrada por exposición abierta,
listo para una sola aprobación humana.

Solo biblioteca estándar de Python. Solo local: entran
archivos, salen archivos, nada se envía a ninguna parte y
no se llama a ningún flujo de filtraciones.

## Disciplina de seguridad

El formato del corpus transporta **solo tipos de
credenciales, nunca valores de credenciales**. Una fila
del corpus nombra la dirección, la fuente, la fecha de
primera observación, y la clase de credencial expuesta
(password, password_hash, token, other). Nunca transporta
una contraseña, y nunca transporta un hash de una
contraseña real. El cargador hace cumplir la regla: un
archivo de corpus con una columna nombrada como un valor
de credencial (password, passwd, plaintext, cleartext,
secret, hash y sus parientes) se rechaza por completo,
con la columna y la razón nombradas en el error. La
herramienta nunca almacena, imprime ni transmite ningún
valor de credencial: ninguno entra jamás en ella.

## Qué calcula

| Salida | Regla |
|---|---|
| Coincidencia | Una entrada del corpus coincide con una dirección de la lista de vigilancia cuando las direcciones normalizadas son iguales (recortadas, en minúsculas) |
| Fusión de duplicados | La misma dirección en la misma fuente con la misma fecha de primera observación cuenta una vez; las filas fusionadas unen sus tipos de credenciales |
| Expediente de exposición | Uno por dirección coincidente: fuentes, primera observación más antigua, tipos de credenciales expuestos |
| Escalación | Una dirección expuesta en más de una fuente se marca como escalada |
| Lista de exempleados | Las exposiciones en direcciones con estado `former` se enumeran para el cierre de la propia cuenta |
| Cierre | Una exposición se cierra solo cuando el archivo de restablecimientos confirma tanto un restablecimiento de contraseña como un segundo factor nuevo; la fecha de cierre es la confirmación más tardía |
| Días abierta | Hoy menos la primera observación mientras está abierta; fecha de cierre menos primera observación una vez cerrada |
| Etapa de persecución | Contada desde la primera observación: etapa 1 alerta (día 0 a 2), etapa 2 persecución (3 a 6), etapa 3 escalación (7 a 13), etapa 4 crítica (14 y más) |

Notas de disciplina, documentadas en el código: un
expediente de exposición por dirección, de modo que una
dirección nunca se persigue dos veces por el mismo
conjunto de filtraciones. Un restablecimiento sin el
segundo factor se registra y se cuenta, y la exposición
permanece abierta: medio cierre no es un cierre. Las
entradas del corpus que no coinciden con ninguna
dirección de la lista de vigilancia no abren nada y se
cuentan como no coincidentes, de modo que un corpus lleno
de extraños produce un registro limpio, no ruido. Un
estado de la lista de vigilancia fuera de la lista
documentada (active, former) nunca se adivina: la
dirección permanece bajo vigilancia y sigue
coincidiéndose, se cuenta ni activa ni exempleada, y el
registro la nombra como no reconocida. Una entrada del
corpus sin fecha legible abre de todos modos una
exposición; su primera observación y sus días abierta se
leen desconocidos y su etapa es la etapa de alerta.

## Formato de entrada

CSV de lista de vigilancia con una fila de encabezado.
Columnas requeridas:

```
address, firm, person_name, role, status, enrolled_date
```

- `address`: la dirección de correo bajo vigilancia
- `firm`: la empresa a la que pertenece la dirección; las
  filas se agrupan por ella, de modo que un solo archivo
  puede llevar varias empresas
- `person_name`, `role`: tal como están escritos en la
  fuente
- `status`: `active` o `former`
- `enrolled_date`: AAAA-MM-DD; puede estar en blanco

CSV de corpus, un archivo por exportación de fuente de
brecha, varios archivos en una ejecución. Columnas
requeridas:

```
address, source, first_seen_date, credential_type
```

- `credential_type`: `password`, `password_hash`, `token`
  u `other`, la clase expuesta, nunca un valor (ver la
  disciplina de seguridad más arriba)

CSV de restablecimientos. Columnas requeridas:

```
address, reset_confirmed_date, second_factor_confirmed_date
```

Cualquiera de las dos fechas puede estar en blanco; en
blanco significa que esa confirmación no ha llegado.
Varias filas para una dirección se fusionan, conservando
la fecha más antigua de cada clase.

## Ejecución

```
python -m credential_watch samples/watchlist-sample.csv --corpus samples/corpus-sample.csv --resets samples/resets-sample.csv --out out --today 2026-12-14
python -m unittest discover -s tests -v
```

`--corpus` acepta varios archivos. `--resets` puede
omitirse, en cuyo caso nada se cierra y cada
restablecimiento se lee no confirmado. `--today` fija la
fecha contra la que se miden los conteos de días abierta
y las etapas de persecución (por defecto: la fecha real
actual). Por empresa, la ejecución escribe
`register-<firm>-<date>.md`, `register-<firm>-<date>.json`
y `chase-<firm>-<date>.md` en el directorio de salida, e
imprime una línea de corpus más una línea de resumen por
empresa.

Los datos de ejemplo son ficticios de principio a fin:
dos empresas, diez direcciones bajo vigilancia, tres
fuentes de brechas ficticias, construidos para ejercer
cada regla (una escalación de varias fuentes en el límite
crítico, un restablecimiento confirmado con el segundo
factor aún pendiente, un cierre limpio, dos direcciones de
exempleados aún en circulación, y dos entradas del corpus
en ninguna lista de vigilancia).

## Límites honestos

- Archivos de corpus locales solamente. Ningún flujo de
  filtraciones en directo, ninguna base de datos de
  brechas y ningún servicio de vigilancia está conectado
  en esta versión: el corpus llega como exportaciones
  guardadas como CSV, y la vigilancia está tan actualizada
  como la exportación más reciente que se le entrega.
- La coincidencia se ejecuta en Python sobre los archivos
  locales en esta versión. Un comparador Rust de alto
  rendimiento es la capa de escala nombrada para corpus a
  escala de listas combinadas; no forma parte de esta
  construcción, y nada aquí reclama su rendimiento.
- Las alertas y las listas de persecución son borradores.
  Una persona aprueba cada persecución antes de que salga
  nada, y el texto sugerido en EN, FR y ES es un texto de
  partida para la voz propia de la empresa, no un mensaje
  enviado.
- El registro lee los archivos que se le entregan. Una
  dirección ausente de la lista de vigilancia no se
  vigila; una fuente ausente de las exportaciones del
  corpus no puede abrir una exposición; una confirmación
  ausente del archivo de restablecimientos deja la
  exposición abierta.
- La coincidencia es por dirección normalizada exacta.
  Los alias, el direccionamiento con más, los buzones
  comodín y los dominios parecidos no se resuelven en esta
  versión.
- La política de contraseñas, las decisiones de cuenta y
  las decisiones de personal permanecen con la empresa,
  nunca con el registro. El registro nombra la exposición
  y cuenta los días; la empresa decide qué ocurre con la
  cuenta.
