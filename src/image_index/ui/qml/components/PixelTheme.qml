pragma Singleton

import QtQuick

QtObject {
    readonly property color paper: "#f1eadb"
    readonly property color paperBright: "#fffaf0"
    readonly property color paperDark: "#d8d0bf"
    readonly property color ink: "#11100e"
    readonly property color inkMuted: "#49463f"
    readonly property color warning: "#9d3d31"
    readonly property color accent: "#315f64"
    readonly property int border: 1
    readonly property int borderStrong: 2
    readonly property int space1: 4
    readonly property int space2: 8
    readonly property int space3: 12
    readonly property int space4: 16
    readonly property int space5: 24
    readonly property int navWidth: 188
    readonly property int inspectorWidth: 344
    readonly property int topHeight: 54
    readonly property int statusHeight: 30
    readonly property int bodySize: 14
    readonly property int smallSize: 12
    readonly property int titleSize: 18
    readonly property string uiFont: "Fusion Pixel 12px Proportional zh_hans"
    readonly property string monoFont: "Fusion Pixel 12px Monospaced zh_hans"
    readonly property int fastMotion: 120
    readonly property int pageMotion: 200

    function snap(value, ratio) {
        return Math.round(value * ratio) / ratio
    }
}
