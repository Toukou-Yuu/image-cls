import QtQuick
import QtQuick.Window

Item {
    id: control
    property real value: 0
    property bool reducedMotion: false
    readonly property real clampedValue: Math.min(1, Math.max(0, value))
    implicitWidth: 100
    implicitHeight: 12

    Rectangle {
        anchors.fill: parent
        color: PixelTheme.paper
        border.color: PixelTheme.ink
        border.width: PixelTheme.hairline(Screen.devicePixelRatio)
    }
    Item {
        x: 2
        y: 2
        width: parent.width - 4
        height: parent.height - 4

        Rectangle {
            id: fill
            width: parent.width * control.clampedValue
            height: parent.height
            color: PixelTheme.ink

            Behavior on width {
                enabled: !control.reducedMotion
                NumberAnimation { duration: 220; easing.type: Easing.OutCubic }
            }
        }

        Repeater {
            model: 15
            Rectangle {
                required property int index
                x: Math.round((index + 1) * parent.width / 16)
                width: 1
                height: parent.height
                color: PixelTheme.paper
            }
        }
    }
}
