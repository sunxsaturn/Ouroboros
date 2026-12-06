import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC2
import QtQuick.Window 2.15
import SddmComponents 2.0 as SDDM

Item {
    id: root
    width: Screen.width
    height: Screen.height

    function readWallpaperPalette() {
        var fallback = {
            accent: "#b52c20",
            accentForeground: "#ffffff"
        }
        try {
            var request = new XMLHttpRequest()
            request.open("GET", "file:///var/lib/sddm/ouroboros/accent.json", false)
            request.send()
            if ((request.status === 0 || request.status === 200)
                    && request.responseText.length > 0
                    && request.responseText.length <= 4096) {
                var saved = JSON.parse(request.responseText)
                var colorPattern = /^#[0-9a-fA-F]{6}$/
                if (saved.schema === 1
                        && typeof saved.accent === "string"
                        && colorPattern.test(saved.accent)) {
                    fallback.accent = saved.accent
                    if (typeof saved.accent_foreground === "string"
                            && colorPattern.test(saved.accent_foreground)) {
                        fallback.accentForeground = saved.accent_foreground
                    }
                }
            }
        } catch (error) {
            // First boot or a missing snapshot safely keeps the crimson default.
        }
        return fallback
    }

    property var wallpaperPalette: readWallpaperPalette()
    property color accentColor: wallpaperPalette.accent
    property color accentForeground: wallpaperPalette.accentForeground

    function performLogin() {
        if (!username.text || !password.text) {
            message.text = "Enter your username and password."
            return
        }
        message.text = ""
        sddm.login(username.text, password.text, session.index)
    }

    Image {
        anchors.fill: parent
        source: "file:///var/lib/sddm/ouroboros/background.png"
        fillMode: Image.PreserveAspectCrop
        asynchronous: true
        cache: false
    }

    Rectangle {
        anchors.fill: parent
        color: "#57070a12"
    }

    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#25000000" }
            GradientStop { position: 1.0; color: "#99000000" }
        }
    }

    Image {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: panel.top
        anchors.bottomMargin: 0
        width: 66
        height: 66
        source: "file:///var/lib/sddm/ouroboros/crest.svg"
        fillMode: Image.PreserveAspectFit
        asynchronous: true
        cache: false
    }

    Rectangle {
        id: panel
        width: 430
        height: 492
        radius: 26
        anchors.centerIn: parent
        color: "#a612151b"
        border.width: 1
        border.color: root.accentColor

        Column {
            anchors.fill: parent
            anchors.margins: 34
            spacing: 16

            Text {
                text: "OUROBOROS"
                color: root.accentColor
                font.pixelSize: 13
                font.weight: Font.DemiBold
                font.letterSpacing: 3
            }

            Text {
                text: "Welcome back"
                color: "#ffffff"
                font.pixelSize: 30
                font.weight: Font.DemiBold
            }

            Text {
                text: "Sign in to continue"
                color: "#c8cbd1"
                font.pixelSize: 14
            }

            Item { width: 1; height: 4 }

            QQC2.TextField {
                id: username
                width: parent.width
                height: 52
                text: userModel.lastUser
                placeholderText: "Username"
                color: "#ffffff"
                selectionColor: root.accentColor
                leftPadding: 16
                rightPadding: 16
                font.pixelSize: 15
                background: Rectangle {
                    radius: 12
                    color: "#4dffffff"
                    border.width: 1
                    border.color: username.activeFocus ? root.accentColor : "#70ffffff"
                }
                onAccepted: password.forceActiveFocus()
            }

            QQC2.TextField {
                id: password
                width: parent.width
                height: 52
                placeholderText: "Password"
                echoMode: TextInput.Password
                color: "#ffffff"
                selectionColor: "#9ba7b8"
                leftPadding: 16
                rightPadding: 16
                font.pixelSize: 15
                background: Rectangle {
                    radius: 12
                    color: "#4dffffff"
                    border.width: 1
                    border.color: password.activeFocus ? root.accentColor : "#70ffffff"
                }
                onAccepted: root.performLogin()
            }

            SDDM.ComboBox {
                id: session
                width: parent.width
                height: 46
                model: sessionModel
                index: sessionModel.lastIndex
                color: "#38ffffff"
                borderColor: root.accentColor
                focusColor: root.accentColor
                hoverColor: root.accentColor
                menuColor: "#171b24"
                textColor: "#f4f5f7"
                arrowColor: root.accentColor
                arrowIcon: Qt.resolvedUrl("arrow-down.svg")
                font.pixelSize: 14
            }

            QQC2.Button {
                id: loginButton
                width: parent.width
                height: 52
                text: "Sign in"
                onClicked: root.performLogin()
                background: Rectangle {
                    radius: 12
                    color: loginButton.down
                        ? Qt.rgba(root.accentColor.r, root.accentColor.g, root.accentColor.b, 0.78)
                        : Qt.rgba(root.accentColor.r, root.accentColor.g, root.accentColor.b, 0.48)
                    border.width: 1
                    border.color: root.accentColor
                }
                contentItem: Text {
                    text: loginButton.text
                    color: root.accentForeground
                    font.pixelSize: 15
                    font.weight: Font.DemiBold
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }
            }

            Text {
                id: message
                width: parent.width
                text: ""
                color: "#f2d5d5"
                font.pixelSize: 12
                wrapMode: Text.WordWrap
                horizontalAlignment: Text.AlignHCenter
            }
        }
    }

    Row {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 28
        spacing: 18

        Text {
            visible: sddm.canReboot
            text: "↻ Restart"
            color: root.accentColor
            font.pixelSize: 13
            MouseArea {
                anchors.fill: parent
                cursorShape: Qt.PointingHandCursor
                onClicked: sddm.reboot()
            }
        }

        Text {
            visible: sddm.canPowerOff
            text: "⏻ Power off"
            color: "#d9dce1"
            font.pixelSize: 13
            MouseArea {
                anchors.fill: parent
                cursorShape: Qt.PointingHandCursor
                onClicked: sddm.powerOff()
            }
        }
    }

    Connections {
        target: sddm
        function onLoginFailed() {
            message.text = "Login failed. Check your credentials and try again."
            password.text = ""
            password.forceActiveFocus()
        }
    }

    Component.onCompleted: {
        if (userModel.lastUser) password.forceActiveFocus()
        else username.forceActiveFocus()
    }
}
