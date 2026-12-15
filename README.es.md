**Español** · [English](README.md)

![Subtítulos para shorts en tu Mac](assets/banner.png)

# Subtítulos para shorts en tu Mac

Convierte un video vertical sin editar en un short con subtítulos animados, en tu propia Mac y gratis.

![Una presentadora dibujada habla mientras aparecen a tiempo los subtítulos, una caja de herramientas, una lista, una etiqueta y la tarjeta de cierre](assets/demo-es.gif)

*El demo usa una presentadora dibujada y una voz de computadora leyendo un guion inventado. No sale ninguna persona ni grabación real.*

## El problema que resuelve

Grabas un video de 60 segundos y después pasas una hora en un editor escribiendo subtítulos, moviendo cada uno hasta que coincida con tu voz y poniendo el mismo título y la misma tarjeta con tu nombre que pusiste la semana pasada. Las apps de subtítulos hacen parte de eso, pero suben tu audio y cobran cada mes.

Esto lo hace con un solo comando. Escucha el video en tu Mac, escribe los subtítulos y agrega gráficos solo donde lo que dijiste los pide.

## Cómo instalarlo

Necesitas una Mac con Apple Silicon (M1 o más nueva) y [Homebrew](https://brew.sh) (un instalador gratis de herramientas para Mac). Abre la app Terminal y corre estas tres líneas, una por una:

1. `brew install ffmpeg python@3.12`
2. `git clone https://github.com/valalfuzzi/shorts-captions-mac && cd shorts-captions-mac`
3. `python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt`

**Sabrás que funcionó cuando** `.venv/bin/python -m shorts_captions --help` muestre la lista de opciones.

## Cómo usarlo

```bash
.venv/bin/python -m shorts_captions ~/Desktop/mi-video.mov --name "Tu Nombre" --handle "@tu_usuario"
```

El video terminado queda al lado del original como `mi-video - short.mp4`. Si lo corres otra vez sale `mi-video - short v2.mp4`, así que nunca se pisa nada.

- La primera vez descarga el modelo de voz (unos 1,6 GB). De ahí en adelante funciona sin internet.
- Sacar el tiempo de cada palabra es lento: cuenta con hasta lo que dura el video (uno de 2 minutos puede tardar hasta 2 minutos en transcribirse). La transcripción se guarda, así que la siguiente corrida del mismo video pasa directo a dibujar.
- Trae reglas para español e inglés y detecta el idioma solo. Para fijarlo: `--language es`.
- Para revisar cómo se ve antes de renderizar, `--still 5` guarda un PNG del segundo 5.

## Lo que aparece en pantalla

Cada gráfico arranca justo cuando se dice una palabra. Si nada de lo que dijiste pide un gráfico, no aparece.

- **Subtítulos:** de 3 a 5 palabras por tarjeta, sin puntuación, sin cortar un nombre por la mitad ni terminar en «de» o «la».
- **Resaltador:** máximo una palabra por tarjeta, entra justo después de que la dices. Primero los nombres de herramientas, después las palabras largas. La última tarjeta se resalta completa.
- **Gancho:** un título en el primer segundo. Si más adelante enumeras cosas, promete cuántas («3 cosas que quiero enseñarte»). Si no, usa tus primeras palabras.
- **Caja de herramientas:** cuando varias frases seguidas empiezan igual («Usa Notion para planear. Usa Figma para diseñar.»), una tarjeta se va llenando, una fila por cosa.
- **Lista «Lo que incluye»:** cuando enumeras dentro de una frase («un trípode, un micrófono y una libreta»), una lista se va marcando contigo.
- **Etiquetas:** aparece una etiqueta cuando nombras una herramienta. Las comunes se detectan solas; agrega las tuyas con `--mention "Sparrow"`, o con una línea debajo: `--mention "Sparrow=Mi app de reservas"`.
- **Tarjeta de cierre:** tu nombre y tu usuario, a tiempo para la pausa antes de tu despedida.

Además corta el silencio antes de tu primera palabra (deja un cuarto de segundo), le da a tu voz una ecualización y compresión suaves, y deja el volumen en -14 LUFS, el nivel al que suenan TikTok, Reels y Shorts.

Los gráficos van en la franja de arriba y los subtítulos en la de abajo, lejos de los botones y textos que esas apps dibujan encima del video. Si tu cara queda donde van los subtítulos, súbelos con `--caption-top 1300` o graba un paso más atrás. Apaga cualquiera de estas piezas con `--no-hook`, `--no-toolbox`, `--no-checklist`, `--no-mentions`, `--no-closing` o `--no-highlight`.

## Hazlo tuyo

Copia `theme.json`, cambia lo que quieras y pásalo con `--theme mi-tema.json`. Lo que no pongas queda como viene.

```json
{
  "highlight": "#00E0FF",
  "accent": "#FF5A36",
  "caption_style": "outline",
  "caption_uppercase": true
}
```

Opciones: `font` y `font_secondary` (rutas a archivos .ttf), `caption_size`, `caption_style` (`plate` u `outline`), `caption_uppercase`, `text`, `plate`, `highlight`, `accent`, `card`, `tag_colors`, `shadow`. La fuente incluida es Poppins, con licencia SIL Open Font License.

## Es seguro porque…

Todo corre en tu Mac. Tu video y tu audio nunca se suben a ningún lado; la única vez que se conecta a internet es para descargar el modelo la primera vez. Lee tu video y escribe un archivo nuevo al lado. El original nunca se cambia ni se borra.

## Lo que viene

Mover los gráficos para que no tapen tu cara, música debajo de la voz, pequeños efectos de sonido en los gráficos, y unir un clip hablando con una grabación de pantalla en un solo comando.

<details>
<summary>Detalles técnicos</summary>

- **Stack:** Python 3.10+, [mlx-whisper](https://github.com/ml-explore/mlx-examples/tree/main/whisper) con `whisper-large-v3-turbo`, Pillow, ffmpeg.
- **Cómo funciona:**

  ```mermaid
  flowchart LR
    A[video] --> B[audio 16 kHz, trozos de 10 min]
    B --> C[mlx-whisper, tiempo por palabra]
    C --> D[recorte + tarjetas]
    D --> E[tablero: piezas y tiempos]
    E --> F[Pillow: cuadros RGBA]
    F --> G[ffmpeg: capa + voz + volumen]
    A --> G
    G --> H[short.mp4]
  ```

  Las transcripciones se guardan en `work/` según la huella del archivo. Las tarjetas salen de una pequeña programación dinámica: reglas fijas (nunca cruzar una pausa de 0,32 s ni el final de una frase, máximo 5 palabras y 3,2 s, nunca partir el nombre de una herramienta, nunca dos herramientas en una tarjeta) y costos por tamaño, por terminar en una palabra de enlace y por empezar otra cláusula a mitad de tarjeta. Cada pieza se decide solo a partir de las palabras. Las piezas que comparten la franja de arriba se esperan entre sí. Los cuadros se dibujan con sprites guardados en caché, los cuadros que no cambian se reutilizan, y los RGBA van directo a ffmpeg por un pipe, sin video intermedio.
- **Por qué Pillow y no un renderizador de navegador:** no pide nada aparte de Python y ffmpeg, funciona con cualquier versión de ffmpeg (no necesita libass) y evita los videos con canal alfa.
- **Qué hay adentro:** `shorts_captions/` (la herramienta: `transcribe.py`, `captions.py`, `board.py`, `render.py`, `media.py`, `safe_zones.py`, `theme.py`, `lang.py`), `theme.json` (el look por defecto), `fonts/` (Poppins y su licencia), `demo/make_demo_clip.py` (arma el clip sintético del demo con Pillow y `say` de macOS), `tests/`.
- **Limitaciones:** hecho para video vertical (lo demás se recorta al centro a 9:16). La lista «Lo que incluye» depende de que Whisper escriba las comas. Hay listas de palabras para español e inglés; otros idiomas usan las reglas del inglés. Las posiciones son franjas fijas, no siguen la cara. Una sola persona hablando.
- **Pruebas:** `.venv/bin/python -m unittest discover -s tests` (sin internet, sin modelo).

</details>

## Preguntas

Lo comparto tal cual: abre un issue y lo reviso cuando pueda. Licencia MIT.

## Más herramientas así

Publico herramientas gratis como esta en mi newsletter, [Val en Nerd Heart](https://valatnerdheart.substack.com).

## Quién lo hizo

Lo hice yo, [Valeria Alfuzzi](https://www.valeriaalfuzzi.com), consultora de Notion y arquitecta de sistemas con IA en [Nerd Heart](https://nerdheart.net). Si quieres algo así para tu negocio, o tienes una idea para mejorarlo, escríbeme a [team@nerdheart.net](mailto:team@nerdheart.net) o pasa por [valeriaalfuzzi.com](https://www.valeriaalfuzzi.com).
