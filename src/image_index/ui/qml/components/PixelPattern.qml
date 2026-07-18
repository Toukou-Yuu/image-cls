import QtQuick

Item {
    id: pattern
    property color foreground: PixelTheme.ink
    property int density: 2
    clip: true

    Repeater {
        model: Math.ceil(pattern.width / 4) * Math.ceil(pattern.height / 4)
        Rectangle {
            required property int index
            readonly property int columns: Math.max(1, Math.ceil(pattern.width / 4))
            x: (index % columns) * 4 + ((Math.floor(index / columns) % 2) * 2)
            y: Math.floor(index / columns) * 4
            width: pattern.density
            height: pattern.density
            color: pattern.foreground
        }
    }
}
