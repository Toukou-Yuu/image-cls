import QtQuick

Item {
    id: control
    property real value: 0
    property color fillColor: PixelTheme.ink
    implicitWidth: 100
    implicitHeight: 10

    Rectangle {
        anchors.fill: parent
        color: PixelTheme.paperBright
        border.color: PixelTheme.ink
        border.width: 1
    }
    Rectangle {
        x: 2
        y: 2
        width: Math.max(0, (parent.width - 4) * Math.min(1, Math.max(0, control.value)))
        height: parent.height - 4
        color: control.fillColor
        Behavior on width {
            enabled: !appViewModel.reducedMotion
            NumberAnimation { duration: PixelTheme.fastMotion; easing.type: Easing.OutQuad }
        }
    }
}
