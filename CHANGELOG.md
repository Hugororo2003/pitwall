# Changelog

Todos los cambios notables de este proyecto se documentan en este archivo.

El formato se basa en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/)
y el proyecto usa [Versionado semántico](https://semver.org/lang/es/).

## [0.2.0] - 2026-12-05

### Añadido

- Instalador para Windows (`pitwall-setup.exe`): se instala sin permisos de administrador y sin tener Python, con acceso en el menú Inicio y en el escritorio.
- pitwall se abre en su propia ventana, sin navegador ni ventana negra. Necesita Microsoft Edge WebView2; el instalador avisa si falta.
- Si abres pitwall estando ya abierto, se trae al frente la ventana que ya había.
- Registro de actividad en `%LOCALAPPDATA%\pitwall\logs\pitwall.log` para ayudar a resolver problemas.
- Paquete para Linux (`pitwall-linux-amd64.deb`, Ubuntu 22.04+, Debian 12+, Mint 21+): aparece en el menú de aplicaciones, abre el panel en el navegador y se cierra solo al cerrar la pestaña.
- Enlaces de descarga que siempre apuntan a la última versión del instalador y del paquete de Linux.

### Cambiado

- Con el instalador, las carreras descargadas, las grabaciones y las preferencias se guardan en `%LOCALAPPDATA%\pitwall` y se conservan al actualizar o desinstalar.
- La web, la guía de instalación y el README explican primero el instalador. El zip con `iniciar.bat` / `iniciar.sh` sigue disponible para macOS y uso avanzado.
- Las releases incluyen el instalador de Windows y el paquete de Linux además del zip.
- En la app de escritorio no hay notificaciones del sistema; los avisos con sonido y voz de radio funcionan igual.

## [0.1.5] - 2026-12-05

### Corregido

- En Windows, el servidor podía dejar de responder si el navegador cortaba conexiones de golpe. Ahora usa un modo de red más estable.
- Ya no aparece en la ventana negra el aviso «ConnectionResetError [WinError 10054]» al recargar o cerrar el panel.

## [0.1.4] - 2026-12-05

### Corregido

- Si hay una sesión de F1 en directo, las repeticiones muestran un aviso claro en español en lugar de un error. OpenF1 bloquea las descargas durante el directo.
- Las carreras ya descargadas se pueden ver aunque haya una sesión en directo, sin conectarse a OpenF1.

## [0.1.3] - 2026-12-04

### Añadido

- Guía de instalación paso a paso en la web (instalar.html), pensada para quien no es informático.
- Acceso directo a la guía dentro del zip de la release.
- Aviso en iniciar.bat e iniciar.sh si se abren desde dentro del zip sin extraerlo.

### Cambiado

- La landing y el README explican cómo extraer el zip y qué hacer con el aviso de Windows.
- La demo de Canadá 2024 usa los nuevos mensajes en español.

## [0.1.2] - 2026-12-03

### Añadido

- Ventana de ayuda en el panel.
- Banner de la demo.
- Página 404.
- Plantillas de issues y de pull request.
- Este CHANGELOG.

### Cambiado

- Más mensajes de dirección de carrera traducidos al español.
- La sesión se marca como finalizada al acabar un replay.
- README con insignias y sección de autor.

## [0.1.1] - 2026-12-03

### Cambiado

- Nuevos estilos del panel, unificados con la landing.
- Nueva landing con estilo de muro de boxes.
- Instalación más sencilla y URL de la demo actualizada.

## [0.1.0] - 2026-12-03

### Añadido

- Motor de ingeniero de carrera: lectura de la sesión, reconstrucción de la carrera vuelta a vuelta, estrategia y alertas (ventana de parada, undercut, parada barata, diferencia que se cierra, caída del neumático, lluvia y dirección de carrera).
- Panel web con torre de tiempos, favoritos y modo replay (1x, 10x, 30x o máxima velocidad).
- Modo directo con conexión al cronometraje oficial de F1, con opción de grabar la sesión.
- Avisos con notificación del navegador, sonido o voz de radio.
- Demo estática para publicar sin backend.
- Landing, lanzadores de arranque para Windows, macOS y Linux, y consola en español.
- Workflows de GitHub Actions para CI y para publicar releases.
- Licencia MIT.

### Cambiado

- Dirección de carrera y estado de pista en español.
- Ajustes para móvil.

### Corregido

- Bandera a cuadros al terminar la carrera.

[0.2.0]: https://github.com/Hugororo2003/pitwall/compare/v0.1.5...v0.2.0
[0.1.5]: https://github.com/Hugororo2003/pitwall/compare/v0.1.4...v0.1.5
[0.1.4]: https://github.com/Hugororo2003/pitwall/compare/v0.1.3...v0.1.4
[0.1.3]: https://github.com/Hugororo2003/pitwall/compare/v0.1.2...v0.1.3
[0.1.2]: https://github.com/Hugororo2003/pitwall/compare/v0.1.1...v0.1.2
[0.1.1]: https://github.com/Hugororo2003/pitwall/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/Hugororo2003/pitwall/releases/tag/v0.1.0
