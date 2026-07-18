import QtQuick
import QtQuick.Window

Item {
    id: control
    property real value: 0
    implicitWidth: 100
    implicitHeight: 12

    Rectangle {
        anchors.fill: parent
        color: PixelTheme.paper
        border.color: PixelTheme.ink
        border.width: PixelTheme.hairline(Screen.devicePixelRatio)
    }
    Row {
        x: 2
        y: 2
        height: parent.height - 4
        spacing: 1
        Repeater {
            model: 16
            Rectangle {
                required property int index
                width: Math.max(1, (control.width - 19) / 16)
                height: parent.height
                color: index / 16 < Math.min(1, Math.max(0, control.value))
                    ? PixelTheme.ink : PixelTheme.paper
            }
        }
    }
}
