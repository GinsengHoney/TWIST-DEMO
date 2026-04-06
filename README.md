# Robotics: Build a Mini Robot from Scratch and Learn to Control It

This article is mainly based on the TWIST2 paper, and walks through building a neck robot by hand. The paper link is provided at the end.

The robot model looks roughly like this:
![Image description](https://i-blog.csdnimg.cn/direct/713e96627706411ab92bd92c23d71524.png)



# 1: 3D Printing Parts
The paper team provides a bill of materials for this robot project:
![Image description](https://i-blog.csdnimg.cn/direct/c6fe0e710cad423eb11e225d4241c635.png)
The ZED MINI stereo camera setup was introduced in my previous post. You can refer to:
https://blog.csdn.net/qq_40514113/article/details/159896039?spm=1001.2014.3001.5501

Some parts can be printed using a 3D PLT printer.

This robot uses dual-servo control, so you need 2 DYNAMIXEL XC330-T288-T servos.

# 2: Assembly
![Image description](https://i-blog.csdnimg.cn/direct/6c2d01e805b7492e98a6c3b71360a037.png)
https://www.youtube.com/watch?v=dkV7V7WJj6E&feature=youtu.be


Final assembly result:
![Image description](https://i-blog.csdnimg.cn/direct/bbae88928fe348c3b5b5dcbf250a01ce.jpeg)


# 3: U2D2 Wiring
Visit the official U2D2 documentation to learn the basic circuit information:
https://emanual.robotis.com/docs/en/parts/interface/u2d2/
![Image description](https://i-blog.csdnimg.cn/direct/8d23f87c871c4a9880097bdf16ddceb0.png)



![Image description](https://i-blog.csdnimg.cn/direct/a2ed5df1d9444ade8d75398361069726.png)
This figure explains the interface layout of the ROBOTIS U2D2 converter. The labels mean:

Type-C USB 2.0: The USB-C port on the right, used to connect to a computer (power + communication).

4Pin UART: The 4-pin UART connector on the upper left, used for serial bus communication (commonly for X-series TTL devices).

3Pin TTL Level: The 3-pin TTL-level connector in the middle upper area (TX/RX/GND).

4Pin RS-485: The 4-pin RS-485 connector on the lower left (for RS-485 servos/devices).

Power LED (Red): Power indicator LED (red). ON means the board is powered.

RxD LED (Blue): Data receive indicator (blue). Blinking means data is being received.

TxD LED (Green): Data transmit indicator (green). Blinking means data is being sent.


![Image description](https://i-blog.csdnimg.cn/direct/05451f69541e4a668e4a8a84102cbeec.png)
This figure shows the U2D2 pinout, listing each pin for the left UART port, middle TTL port, and right RS-485 port.

UART (4Pin)

PIN1: GND
PIN2: N/C
PIN3: TxD
PIN4: RxD
RS-485 (4Pin)

PIN1: GND
PIN2: N/C
PIN3: D+
PIN4: D-
TTL (3Pin)

PIN1: GND
PIN2: N/C
PIN3: Data (half-duplex single-wire data)



![Image description](https://i-blog.csdnimg.cn/direct/f619ded058e5480085e21b9a2c3825a5.png)
This figure shows the U2D2 data routing logic (Data Flow Control). The key points are:

Data sent from the PC (USB -> UART Tx) is broadcast to all three interfaces:
3PIN TTL

4PIN RS-485

4PIN UART

Returned data (to USB -> UART Rx) is selected from a single source:
If it comes from TTL, it follows the TTL route.

If it comes from RS-485, it follows the RS-485 route.

If it comes from UART, it follows the UART route.


In this tutorial, I use the 3PIN TTL interface. The black wire from the DC power jack (the round connector) is connected to GND, and the orange wire from the servo is connected to Data. If your wiring differs, refer to the documentation above and connect accordingly.
![Image description](https://i-blog.csdnimg.cn/direct/72463c873a8b4188a5c6cd01742e68b8.jpeg)

# 4. Software Setup
Software used in this tutorial:
UsbTreeView: Used to inspect information for each interface on your computer.
![Image description](https://i-blog.csdnimg.cn/direct/af108a4e389b4f7e9c57168e84df28ec.png)


DYNAMIXEL Wizard 2.0: Used to inspect robot (servo) information through a USB Type-C/USB 3.0 cable. When connected, the U2D2 power LED turns red; when receiving data, the green LED blinks.
![Image description](https://i-blog.csdnimg.cn/direct/fc9abbe150ba4915971e6b49e1f4b224.png)
Click SCAN. In my case, two servos are detected:
![Image description](https://i-blog.csdnimg.cn/direct/645d1f1443da4701b46b30b9165ac525.png)


Now we can write scripts to send commands to the robot servos and control movement. The Python examples for synchronous control and the GUI live in **this repository** (`xc430_sync_control.py`, `xc430_gui.py`).

## Quick start (Python)

```bash
pip install -r requirements.txt
python xc430_sync_control.py --port COM6 --baud 57600
python xc430_gui.py
```

Adjust `--port` and `--baud` to match your setup.

![Image description](https://i-blog.csdnimg.cn/direct/4957a183d6604d419b96959bdb215a88.png)


![Image description](https://i-blog.csdnimg.cn/direct/57bfdc818e54407ab393031f0afc422f.png)

Finally, here is the effect with ZED M mounted:



![Image description](https://i-blog.csdnimg.cn/direct/02f5c06bbc45494caab02d31491d95c6.png)








Last but not least, thanks to the paper authors for open-sourcing this project so we can learn together.

TWIST2 Scalable, Portable, and Holistic Humanoid Data Collection System
https://arxiv.org/html/2511.02832v1
