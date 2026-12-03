import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Window 2.15
import SddmComponents 2.0

Item {
    id: root
    width: Screen.width
    height: Screen.height

    Image {
        anchors.fill: parent
        source: config.background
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

    Rectangle {
        id: panel
        width: 430
        height: 492
        radius: 26
        anchors.centerIn: parent
        color: "#a612151b"
        border.width: 1
        border.color: "#66ffffff"

        Column {
            anchors.fill: parent
            anchors.margins: 34
            spacing: 16

            Text {
                text: "OUROBOROS"
                color: "#f4f5f7"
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

            TextField {
                id: username
                width: parent.width
                height: 52
                text: userModel.lastUser
                placeholderText: "Username"
                color: "#ffffff"
                selectionColor: "#9ba7b8"
                leftPadding: 16
                rightPadding: 16
                font.pixelSize: 15
                background: Rectangle {
                    radius: 12
                    color: "#4dffffff"
                    border.width: 1
                    border.color: "#70ffffff"
                }
                onAccepted: password.forceActiveFocus()
            }

            TextField {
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
                    border.color: "#70ffffff"
                }
                onAccepted: loginButton.clicked()
            }

            ComboBox {
                id: session
                width: parent.width
                height: 46
                model: sessionModel
                currentIndex: sessionModel.lastIndex
                textRole: "name"
                background: Rectangle {
                    radius: 12
                    color: "#38ffffff"
                    border.width: 1
                    border.color: "#55ffffff"
                }
                contentItem: Text {
                    leftPadding: 14
                    text: session.displayText
                    color: "#f4f5f7"
                    verticalAlignment: Text.AlignVCenter
                    elide: Text.ElideRight
                }
            }

            Button {
                id: loginButton
                width: parent.width
                height: 52
                text: "Sign in"
                onClicked: {
                    if (!username.text || !password.text) {
                        message.text = "Enter your username and password."
                        return
                    }
                    message.text = ""
                    sddm.login(username.text, password.text, session.currentIndex)
                }
                background: Rectangle {
                    radius: 12
                    color: loginButton.down ? "#8cffffff" : "#66ffffff"
                    border.width: 1
                    border.color: "#aaffffff"
                }
                contentItem: Text {
                    text: loginButton.text
                    color: "#111318"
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
            color: "#d9dce1"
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
