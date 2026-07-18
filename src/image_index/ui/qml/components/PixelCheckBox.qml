import QtQuick
import QtQuick.Controls
import QtQuick.Window

CheckBox {
    id: control
    spacing: 8
    activeFocusOnTab: true
    indicator: Rectangle {
        implicitWidth: 18
        implicitHeight: 18
        x: control.leftPadding
        y: parent.height / 2 - height / 2
        color: control.checked ? PixelTheme.ink : PixelTheme.paper
        border.color: PixelTheme.ink
        border.width: control.activeFocus
            ? 2 * PixelTheme.hairline(Screen.devicePixelRatio)
            : PixelTheme.hairline(Screen.devicePixelRatio)
        PixelText {
            anchors.centerIn: parent
            text: control.checked ? "X" : ""
            tone: "inverse"
            mono: true
        }
    }
    contentItem: PixelText {
        leftPadding: control.indicator.width + control.spacing
        text: control.text
        verticalAlignment: Text.AlignVCenter
    }
}
