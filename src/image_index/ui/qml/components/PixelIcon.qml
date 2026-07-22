import QtQuick

Item {
    id: icon
    property string name: "folder"
    property color foreground: PixelTheme.ink
    property int pixelScale: 2
    implicitWidth: 16
    implicitHeight: 16

    readonly property var glyphs: ({
        "folder": ["00000000", "01110000", "01011110", "01000010", "01000010", "01111110", "00000000", "00000000"],
        "save": ["01111110", "01011010", "01011010", "01000010", "01011010", "01011010", "01111110", "00000000"],
        "search": ["00111000", "01000100", "01000100", "00111000", "00010000", "00001000", "00000100", "00000000"],
        "close": ["00000000", "01000010", "00100100", "00011000", "00011000", "00100100", "01000010", "00000000"],
        "grid": ["01101100", "01101100", "00000000", "01101100", "01101100", "00000000", "00000000", "00000000"],
        "list": ["01011110", "00000000", "01011110", "00000000", "01011110", "00000000", "00000000", "00000000"],
        "content": ["00000000", "00111000", "01111100", "11111110", "00111000", "00111000", "00000000", "00000000"],
        "style": ["00111000", "01000100", "10010010", "10100010", "10000100", "01001000", "00110000", "00000000"],
        "cluster": ["00010000", "00010000", "01111100", "01010100", "11010110", "00000000", "00000000", "00000000"],
        "review": ["01111100", "01000100", "01010100", "01001100", "01000100", "01111100", "00000000", "00000000"],
        "settings": ["00101000", "00010000", "01111100", "00010000", "00101000", "00000000", "00000000", "00000000"],
        "filter": ["01111110", "00111100", "00011000", "00011000", "00011000", "00000000", "00000000", "00000000"],
        "terminal": ["01111110", "01000010", "01100010", "01010010", "01001110", "01111110", "00000000", "00000000"],
        "pause": ["00100100", "00100100", "00100100", "00100100", "00100100", "00000000", "00000000", "00000000"],
        "status": ["00111000", "01000100", "10101010", "10010010", "01000100", "00111000", "00000000", "00000000"]
    })

    Canvas {
        id: canvas
        anchors.centerIn: parent
        width: 8 * icon.pixelScale
        height: 8 * icon.pixelScale
        antialiasing: false
        renderStrategy: Canvas.Cooperative
        onPaint: {
            const ctx = getContext("2d")
            ctx.reset()
            ctx.fillStyle = icon.foreground
            const rows = icon.glyphs[icon.name] || icon.glyphs.status
            for (let y = 0; y < 8; ++y) {
                for (let x = 0; x < 8; ++x) {
                    if (rows[y][x] === "1")
                        ctx.fillRect(x * icon.pixelScale, y * icon.pixelScale,
                                     icon.pixelScale, icon.pixelScale)
                }
            }
        }
        Connections {
            target: icon
            function onNameChanged() { canvas.requestPaint() }
            function onForegroundChanged() { canvas.requestPaint() }
        }
    }
}
