import QtQuick

Item {
    id: pattern
    property color foreground: PixelTheme.ink
    property int density: 2
    clip: true

    onForegroundChanged: canvas.requestPaint()
    onDensityChanged: canvas.requestPaint()

    Canvas {
        id: canvas
        anchors.fill: parent
        antialiasing: false

        onPaint: {
            const context = getContext("2d")
            context.clearRect(0, 0, width, height)
            context.fillStyle = pattern.foreground
            for (let y = 0, row = 0; y < height; y += 4, row += 1) {
                const offset = row % 2 === 0 ? 0 : 2
                for (let x = offset; x < width; x += 4)
                    context.fillRect(x, y, pattern.density, pattern.density)
            }
        }
    }
}
