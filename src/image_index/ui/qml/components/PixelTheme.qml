pragma Singleton

import QtQuick

QtObject {
    // Strict 1-bit contract. Semantic state is expressed with inversion,
    // borders and patterns; never by introducing another colour.
    readonly property color paper: "#ffffff"
    readonly property color paperBright: "#ffffff"
    readonly property color paperDark: "#ffffff"
    readonly property color ink: "#000000"
    readonly property color inkMuted: "#000000"
    readonly property color warning: "#000000"
    readonly property color accent: "#000000"

    readonly property int border: 1
    readonly property int borderStrong: 2
    readonly property int space1: 4
    readonly property int space2: 8
    readonly property int space3: 12
    readonly property int space4: 16
    readonly property int space5: 24
    readonly property int navWidth: 164
    readonly property int inspectorWidth: 384
    readonly property int topHeight: 64
    readonly property int statusHeight: 30

    // Fusion Pixel is built on a 12 px source grid. Deliberately keep the
    // type scale small so glyphs are not rendered at arbitrary sizes.
    readonly property int microSize: 10
    readonly property int smallSize: 12
    readonly property int bodySize: 12
    readonly property int titleSize: 16
    readonly property int displaySize: 24
    readonly property string uiFont: "Fusion Pixel 12px Prop zh_hans"
    readonly property string monoFont: "Fusion Pixel 12px Mono zh_hans"

    readonly property int fastMotion: 120
    readonly property int pageMotion: 160

    function snap(value, ratio) {
        const safeRatio = ratio > 0 ? ratio : 1
        return Math.round(value * safeRatio) / safeRatio
    }

    function hairline(ratio) {
        const safeRatio = ratio > 0 ? ratio : 1
        return 1 / safeRatio
    }
}
