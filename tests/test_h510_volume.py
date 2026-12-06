from pathlib import Path
import json
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from audio import volume  # noqa: E402

H510 = "alsa_output.usb-XiiSound_Technology_Corporation_H510-PRO_Wireless_headset-00.analog-stereo"
DUAL_OUT = "alsa_output.usb-Sony_Interactive_Entertainment_Wireless_Controller-00.analog-stereo"
DUAL_IN = "alsa_input.usb-Sony_Interactive_Entertainment_Wireless_Controller-00.mono-fallback"


def h510_graph(soft=True, include=True):
    device={"id":92,"type":"PipeWire:Interface:Device","info":{"props":{
        "alsa.components":"USB040b:0897","api.alsa.soft-mixer":soft}}}
    sink={"id":90,"type":"PipeWire:Interface:Node","info":{"props":{
        "media.class":"Audio/Sink","node.name":H510,"device.id":"92"}}}
    return json.dumps([device,sink] if include else [device])


class VolumeHotkeyTests(unittest.TestCase):
    def dual_runner(self, output_default=True, input_default=True):
        calls=[]
        state={"out":0.5,"in":0.5,"out_muted":False,"in_muted":False}
        def runner(argv,**kwargs):
            calls.append(list(argv))
            if argv==["wpctl","list","audio","sinks"]:
                mark="*" if output_default else ""
                out=f"ID\tNAME\tTYPE\tDEFAULT\n47\t{DUAL_OUT}\tAudio/Sink\t{mark}\n"
            elif argv==["wpctl","list","audio","sources"]:
                mark="*" if input_default else ""
                out=f"ID\tNAME\tTYPE\tDEFAULT\n48\t{DUAL_IN}\tAudio/Source\t{mark}\n"
            elif argv in (["wpctl","get-volume","47"],["wpctl","get-volume","48"]):
                k="out" if argv[-1]=="47" else "in"
                out=f"Volume: {state[k]:.2f}"+(" [MUTED]" if state[k+"_muted"] else "")+"\n"
            elif len(argv)==4 and argv[:2]==["wpctl","set-volume"]:
                k="out" if argv[2]=="47" else "in"; state[k]=float(argv[3]); out=""
            elif len(argv)==4 and argv[:2]==["wpctl","set-mute"]:
                k="out" if argv[2]=="47" else "in"; state[k+"_muted"]=argv[3]=="1"; out=""
            else:
                raise AssertionError(argv)
            return subprocess.CompletedProcess(argv,0,stdout=out,stderr="")
        return calls,runner,state

    def h510_runner(self,soft=True,include=True):
        calls=[]; state={"percent":25,"muted":False}
        def runner(argv,**kwargs):
            calls.append(list(argv))
            if argv==["wpctl","list","audio","sinks"]:
                out=f"ID\tNAME\tTYPE\tDEFAULT\n90\t{H510}\tAudio/Sink\t*\n"
            elif argv==["pw-dump"]: out=h510_graph(soft,include)
            elif argv==["pactl","get-sink-volume",H510]:
                out=f"Volume: front-left: 16384 / {state['percent']}% / -36dB, front-right: 16384 / {state['percent']}% / -36dB\n"
            elif argv==["pactl","get-sink-mute",H510]: out=f"Mute: {'yes' if state['muted'] else 'no'}\n"
            elif len(argv)==4 and argv[:3]==["pactl","set-sink-volume",H510]:
                state["percent"]=int(argv[3].rstrip("%")); out=""
            elif len(argv)==4 and argv[:3]==["pactl","set-sink-mute",H510]:
                state["muted"]=argv[3]=="1"; out=""
            else: raise AssertionError(argv)
            return subprocess.CompletedProcess(argv,0,stdout=out,stderr="")
        return calls,runner,state

    def test_dualsense_default_output_keys_adjust_selected_pipewire_endpoint(self):
        calls,runner,state=self.dual_runner()
        self.assertEqual(volume.run_action("up",runner=runner),"default-output")
        self.assertAlmostEqual(state["out"],0.55)
        volume.run_action("down",runner=runner)
        self.assertAlmostEqual(state["out"],0.50)
        self.assertNotIn(["pw-dump"],calls)

    def test_dualsense_output_mute_uses_selected_object(self):
        calls,runner,state=self.dual_runner()
        volume.run_action("mute",runner=runner)
        self.assertTrue(state["out_muted"])
        self.assertIn(["wpctl","set-mute","47","1"],calls)

    def test_dualsense_microphone_chords_adjust_selected_input(self):
        calls,runner,state=self.dual_runner()
        self.assertEqual(volume.run_microphone_action("up",runner=runner),"default-input")
        self.assertAlmostEqual(state["in"],0.55)
        volume.run_microphone_action("mute",runner=runner)
        self.assertTrue(state["in_muted"])
        self.assertIn(["wpctl","set-volume","48","0.55"],calls)
        self.assertIn(["wpctl","set-mute","48","1"],calls)

    def test_other_connected_h510_never_intercepts_dualsense_default(self):
        calls,runner,state=self.dual_runner()
        volume.run_action("up",runner=runner)
        self.assertAlmostEqual(state["out"],0.55)
        self.assertNotIn(["pw-dump"],calls)

    def test_selected_h510_keeps_identity_and_soft_mixer_safety_path(self):
        calls,runner,state=self.h510_runner()
        self.assertEqual(volume.run_action("up",runner=runner),"h510")
        self.assertEqual(state["percent"],30)
        self.assertIn(["pw-dump"],calls)

    def test_selected_h510_mute_uses_explicit_safe_state_and_verifies_it(self):
        calls,runner,state=self.h510_runner()
        volume.run_action("mute",runner=runner)
        self.assertTrue(state["muted"])
        self.assertIn(["pactl","set-sink-mute",H510,"1"],calls)

    def test_selected_h510_without_soft_mixer_fails_closed(self):
        calls,runner,state=self.h510_runner(soft=False)
        with self.assertRaisesRegex(volume.VolumeControlError,"software mixer is not active"):
            volume.run_action("up",runner=runner)
        self.assertFalse(any(c[:2]==["pactl","set-sink-volume"] for c in calls))

    def test_selected_h510_without_node_fails_closed(self):
        calls,runner,state=self.h510_runner(include=False)
        with self.assertRaisesRegex(volume.VolumeControlError,"could not be matched"):
            volume.run_action("up",runner=runner)

    def test_missing_default_device_fails_without_modifying_anything(self):
        def runner(argv,**kwargs):
            return subprocess.CompletedProcess(argv,0,stdout="ID\tNAME\tTYPE\tDEFAULT\n47\t"+DUAL_OUT+"\tAudio/Sink\t\n",stderr="")
        with self.assertRaisesRegex(volume.VolumeControlError,"Expected exactly one default"):
            volume.run_action("up",runner=runner)

    def test_hyprland_and_settings_bind_output_and_microphone_to_same_helper(self):
        lua=(ROOT/"config/hyprland/hyprland.lua").read_text(encoding="utf-8")
        keys=(ROOT/"scripts/settings/keybindings.py").read_text(encoding="utf-8")
        for action in ("mic-up","mic-down","mic-mute"):
            self.assertIn(action,lua)
            self.assertIn(action,keys)


if __name__ == "__main__":
    unittest.main()
