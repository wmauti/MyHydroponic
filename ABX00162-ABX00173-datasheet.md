Arduino® UNO Q
User Manual
SKU: ABX00162-ABX00173
Description
Arduino® UNO Q (hereafter UNO Q) is a single-board computer that combines the Qualcomm® Dragonwing™
QRB2210 Microprocessor (MPU), a quad-core Arm® Cortex®-A53 running Debian Linux OS, with the
STMicroelectronics STM32U585 Microcontroller (MCU), an Arm® Cortex®-M33 running Arduino Core on Zephyr OS.
The Linux system and the microcontroller communicate through Bridge, Arduino’s RPC (Remote Procedure Call)
library. This allows Arduino sketches on the microcontroller to access Linux services for high-level tasks, while Linux
applications can interact with microcontroller peripherals to handle real-time operations within the same project.
UNO Q comes with embedded eMMC storage (options 16 GB, 32 GB) and LPDDR4X SDRAM (options 2 GB, 4 GB) to
run Linux and your projects smoothly. It features dual-band Wi-Fi® 5 and Bluetooth® 5.1 for wireless connectivity, a
USB-C® connector with power delivery input and video output, and Arduino-compatible headers for easy
expansion with shields, carriers, and accessories.
UNO Q integrates seamlessly with Arduino App Lab, enabling developers to combine Arduino sketches, Linux
applications, and AI models in one environment. App Lab can run directly on the board or from a connected PC,
offering ready-to-use examples, and the flexibility to create custom apps tailored to your projects.
1 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
Target Areas
Prototyping, Edge AI & ML, Machine Vision, Education, Smart Devices, Robotics, Home and Building Automation,
Gaming
| 2 / 109 | Arduino® UNO Q | Modified: 26/06/2026 |
| ------- | -------------- | -------------------- |

Arduino® UNO Q
CONTENTS
1 Application Examples 7
2 Features 8
2.1 UNO Q Variants 8
2.2 General Specifications Overview 8
2.2.1 Processing & Memory 8
2.2.2 Connectivity & Media 9
2.2.3 Expansion & Headers 10
2.3 Related Products 11
3 Ratings 12
3.1 Input Power 12
3.2 Recommended Operating Conditions 13
3.3 On-Board Voltage Rails 13
4 Functional Overview 14
4.1 Pinout 14
4.2 Block Diagram 15
4.3 Power Supply 15
5 UI & Indicators 17
6 MPU & MCU 18
6.1 Application Processor (MPU) 18
6.2 Real-Time Microcontroller (MCU) 18
7 Inter-Processor Communication 19
8 Hardware Acceleration 20
8.1 Graphics Acceleration 20
8.2 Video Acceleration 21
8.2.1 GStreamer Integration 21
8.3 OpenCL Support 22
9 Peripherals 23
9.1 JMISC (B1) (JMISC1) - Pin Map 24
9.2 JMEDIA (B2) (JMEDIA1) - Pin Map 27
9.3 Qwiic (A4) (QWIIC1) - Pin Map 29
9.4 JSPI (A5) (JSPI1) - Pin Map 29
9.5 JCTL (A1) (JCTL1) - Pin Map 29
9.6 JDIGITAL (A2) (JDIGITAL1) - Pin Map 30
3 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
9.7 JANALOG (A3) (JANALOG1) - Pin Map 31
10 High-Speed Peripherals 32
11 Device Operation 33
11.1 Getting Started - Arduino App Lab 33
11.2 Bricks 34
11.3 Hello World 35
11.4 How to Check the App Is Running 35
11.5 Power Button 36
11.6 Online Resources 36
12 Mechanical Information 37
13 中⽂
14 应⽤⽰例
15 特点
15.1 UNO Q 型号
15.2 ⼀般规格概述
15.2.1 处理器与内存
15.2.2 连接性与媒体
15.2.3 扩展与头
15.3 相关产品
16 额定值
16.1 输⼊电源
16.2 建议运⾏条件
16.3 板载电压轨
17 功能概述
17.1 引脚布局
17.2 ⽅框图
17.3 电源
18 ⽤⼾界⾯与指⽰器
19 MPU & MCU 51
19.1 应⽤处理器（MPU）
19.2 实时微控制器（MCU）
20 处理器间通信
21 硬件加速
21.1 图形加速
21.2 视频加速
21.2.1 GStreamer集成
4 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
21.3 OpenCL⽀持
22 外设
22.1 JMISC (B1) (JMISC1) - 引脚功能概述
22.2 JMEDIA (B2) (JMEDIA1) - 引脚功能概述
22.3 Qwiic (A4) (QWIIC1) - 引脚功能概述
22.4 JSPI (A5) (JSPI1) - 引脚功能概述
22.5 JCTL (A1) (JCTL1) - 引脚功能概述
22.6 JDIGITAL (A2) (JDIGITAL1) - 引脚功能概述
22.7 JANALOG (A3) (JANALOG1) - 引脚功能概述
23 ⾼速外围设备
24 电路板操作
24.1 ⼊⻔指南 - Arduino App Lab
24.2 Bricks 65
24.3 Hello World 65
24.4 如何检查应⽤程序是否正在运⾏
24.5 电源按钮
24.6 在线资源
25 机械层信息
26 Português 69
27 Exemplos De Aplicações 71
28 Características 72
28.1 UNO Q Variantes 72
28.2 Especificações Gerais 72
28.2.1 Processamento & Memória 72
28.2.2 Conectividade & Mídia 73
28.2.3 Expansão & Conectores 74
28.3 Produtos Relacionados 75
29 Classificações 76
29.1 Potência De Entrada 76
29.2 Condições Operacionais Recomendadas 77
29.3 Tensão De Alimentação Integrada 77
30 Funções Gerais 78
30.1 Pinout 78
30.2 Diagrama De Blocos 79
30.3 Fonte De Alimentação 79
31 IU & Indicadores 81
5 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
32 MPU & MCU 82
32.1 Processador De Aplicações (MPU) 82
32.2 Microcontrolador Em Tempo Real (MCU) 82
33 Comunicação Entre Processadores 83
34 Aceleração Hardware 84
34.1 Aceleração Gráfica 84
34.2 Aceleração Vídeo 85
34.2.1 Integração GStreamer 85
34.3 Suporte a OpenCL 86
35 Periféricos 87
35.1 JMISC (B1) (JMISC1) - Mapa De Pin 88
35.2 JMEDIA (B2) (JMEDIA1) - Mapa De Pin 90
35.3 Qwiic (A4) (QWIIC1) - Mapa De Pin 92
35.4 JSPI (A5) (JSPI1) - Mapa De Pin 92
35.5 JCTL (A1) (JCTL1) - Mapa De Pin 92
35.6 JDIGITAL (A2) (JDIGITAL1) - Mapa De Pin 93
35.7 JANALOG (A3) (JANALOG1) - Mapa De Pin 94
36 Periféricos Alta Velocidade 95
37 Operação Do Dispositivo 96
37.1 Introdução - Arduino App Lab 96
37.2 Bricks 97
37.3 Hello World 98
37.4 Como Verificar Se O App Está Em Execução 98
37.5 Botão De Alimentação 99
37.6 Recursos Online 99
38 Informações Mecânicas 100
39 RED / UK 103
39.1 Radio Equipment Information (RED Compliance) 105
40 FCC 105
41 ISED 106
42 MIC 107
43 SRRC 107
44 ICASA 107
45 NCC 108
46 ANATEL 108
6 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
1 Application Examples
UNO Q combines an AI-capable Linux processor with a real-time microcontroller, delivering the best of high-level
computing and deterministic control. Alongside this dual architecture, it supports a broad ecosystem of Arduino
shields, carriers, Modulino® nodes, and third-party accessories, making it a flexible platform for diverse
applications.
Prototyping: Rapid proof-of-concepts such as vision-based inspection tools, smart kiosks, or compact edge
computers with built-in connectivity.
Education: Teaching Linux, real-time programming, AI, and computer vision through project-based learning,
from science experiments to interactive educational robots.
Robotics: Autonomous delivery robots, gesture-following companions, and robotic arms with visual feedback,
combining Linux vision with MCU-driven motor control.
Smart Consumer Devices: DIY smart cameras, interactive displays, or AR projects powered by dual cameras
and GPU acceleration.
Home & Building Automation: Smart doorbells with facial recognition, voice-controlled systems, and
personalized climate hubs.
Gaming: Retro console emulation, custom arcade cabinets, or enhanced gameplay with gesture-based
controls, face tracking, and real-time feedback.
7 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
2 Features
2.1 UNO Q Variants
UNO Q is available in two variants:
ABX00162: 2 GB RAM, 16 GB on-board storage
ABX00173: 4 GB RAM, 32 GB on-board storage
2.2 General Specifications Overview
2.2.1 Processing & Memory
Subsystem Details
- Qualcomm Dragonwing™ QRB2210 - System-on-Chip (SoC) (MPU) (SOC1): 4 × Arm Cortex-A53
@ 2.0 GHz, 64-bit
- Adreno 702 GPU @ 845 MHz (3D graphics)
Main MPU - Dual ISPs: 13 MP + 13 MP or 25 MP @ 30 fps
- Debian OS (upstream support)
- I/O: USB 3.1 with Role-Switching Capabilities over USB Connector, SDIO 3.0, 4-lane MIPI-CSI-2 &
4-lane MIPI-DSI
Real-time MCU - ST STM32U585 (MCU) (MCU1), Arm Cortex-M33 up to 160 MHz
- Arduino Core on Zephyr OS
8 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
Subsystem Details
- 2 MB Flash, 786 kB SRAM
- eMMC 16 or 32 GB options (EMMC1) for OS/data
System
Memory
- LPDDR4X 2GB or 4 GB options (single-rank, 32-bit) (DRAM1)
The Qualcomm Dragonwing™ QRB2210 I/O operates at 1.8 V. The MPU drives the MIPI-CSI-2 camera and MIPI-DSI
display interfaces on JMEDIA, and the 1.8 V MPU (SoC) GPIO and audio endpoints exposed on JMISC. JMISC is a
mixed-voltage header that also carries 3.3 V MCU signals and analog audio alongside the 1.8 V MPU lines.
DisplayPort video is provided by the on-board ANX7625, which converts the MPU's MIPI-DSI to DisplayPort Alt-Mode
on USB-C. The same MIPI-DSI signal is also exposed on the JMEDIA header. The two are multiplexed, not
independent, so only one display output, either USB-C DisplayPort Alt-Mode or JMEDIA MIPI-DSI, can be active at a
time. The STM32U585 manages ADC, PWM, CAN, the LED matrix, and the 3.3 V headers (JDIGITAL, JANALOG, JSPI,
and Qwiic).
2.2.2 Connectivity & Media
Subsystem Details
- WCBN3536A (Qualcomm WCN3980) (U2901)
Wireless
Module
- Wi-Fi® 5 802.11a/b/g/n/ac (dual-band) + Bluetooth® 5.1
USB-C Port - USB 3.1 with Role-Switching Capabilities
(JUSB1)
- DisplayPort Alt-Mode via the ANX7625 DSI-to-DP bridge (U3001) (SuperSpeed differential pairs
on the Type-C are routed for DP Alt Mode)
- Video output (SBC mode): Supports Full HD (1920 × 1080p) displays, optimal resolution is
9 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
| Subsystem | Details |     |     |
| --------- | ------- | --- | --- |
1280 × 720p
- This MIPI-DSI signal is shared with the JMEDIA header, only one display output (USB-C or
JMEDIA) is active at a time
- USB Power Delivery negotiation requests a 5 V / 3 A contract only (no higher-voltage profiles)
- VBUS load-switch/back-drive protection (Q2801)
The wireless module uses SDIO for Wi-Fi® data and a UART for Bluetooth® control, with a shared PCB antenna.
2.2.3 Expansion & Headers
| Interface | Voltage & Pin |     |     |
| --------- | ------------- | --- | --- |
Details
| (Connector) | Count |     |     |
| ----------- | ----- | --- | --- |
- High-speed camera/display lanes (MIPI DSI, CSI)
- Camera control bus (CCI I²C) - dedicated, not general-purpose GPIO
| JMEDIA (JMEDIA1) | 1.8 V signals, 60-pin |     |     |
| ---------------- | --------------------- | --- | --- |
- Camera clocks (SOC_CAM_MCLK0/1)
- Also carries power rails (+3V3 OUT, VIN IN) and GND
| JMISC (JMISC1) | Mixed 1.8 V / 3.3 V, | - Mixed GPIO and SDIO |     |
| -------------- | -------------------- | --------------------- | --- |
60-pin
- MCU peripherals: SDMMC1, TRACE, PSSI (parallel camera), I²C4,
MCO/CRS_SYNC, OPAMP1 pins
- Audio endpoints: Mic2 INP/INM/BIAS, Headphone L/R + REF, LineOut
P/M, Earpiece P/R, HS_DET
| 10 / 109 |     | Arduino® UNO Q | Modified: 26/06/2026 |
| -------- | --- | -------------- | -------------------- |

Arduino® UNO Q
Interface Voltage & Pin
Details
(Connector) Count
- MPU (SoC) GPIO banks (SE0) at 1.8 V
- Also carries power rails (+5V USB OUT, +3V3 OUT, +1V8 OUT, VBAT
OUT, VCOIN IN) and GND
- SE4 UART console
- Forced USB boot input
JCTL (JCTL1) 1.8 V, 10-pin - PMIC reset input
- VBUS power-switch disable
- 1.8 V rail and GND
JDIGITAL
3.3 V, 18-pin - Digital I/O for SPI, I²C, UART, PWM, CAN
(JDIGITAL1)
- Analog I/O
JANALOG
3.3 V, 14-pin
(JANALOG1)
- ADC channels and references
- Dedicated SPI: MOSI, MISO, SCLK
- MCU reset (NRST)
3.3 V logic, 6-pin + 5
JSPI (JSPI1)
V VBUS
- Ground
- 5 V VBUS (USB power)
Qwiic (QWIIC1) 3.3 V, 4-pin - I²C (Qwiic ecosystem)
2.3 Related Products
Arduino UNO shields via JDIGITAL and JANALOG
UNO Q compatible carrier boards
Full 24-pin USB-C cable
USB-C dongle with external power delivery capabilities
11 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
3 Ratings
3.1 Input Power
UNO Q Input Methods
| Source      | Voltage Range |        | Maximum Current | Connector               |     |
| ----------- | ------------- | ------ | --------------- | ----------------------- | --- |
| USB-C VBUS  |               | 5 V    | up to 3 A       | USB-C connector         |     |
| VIN (DC IN) |               | 7-24 V |                 | - JMEDIA, JANALOG (VIN) |     |
| 5 V Pin     |               | 5 V    | up to 3 A       | JANALOG                 |     |
UNO Q supports dual power inputs: a USB-C port and a 7-24V DC input. Over USB Power Delivery, it requests only
the 5 V / 3 A contract and does not request higher-voltage PD profiles. Use a supply and cable rated for 5 V at 3 A to
avoid undervoltage during short activity peaks such as wireless bursts or display initialization. A regulated external
5 V DC source can also be used to supply power to the board via the 5 V pin on the JANALOG header.
USB-C VBUS and the 5 V output of the 7-24 V buck are diode-OR combined onto the system 5 V bus (5V_SYS). From
5V_SYS, the design derives the 3.8 V pre-regulator node and, subsequently, the 3.3 V. The PMIC, powered by
5V_SYS, derives the 1.8V rail.
Reverse-polarity protection: Verified with -24 V applied to DC IN. The operation is specified only with the correct
polarity. Do not apply reverse voltage during normal use.
Schottky OR path: Forward-voltage drop from the buck output to 5V_SYS was measured as follows (JANALOG VIN
injection, Rigol DP832 supply in series, Keithley DMM6500 measurement, 8542B active load). Power dissipation is
calculated as P = I × Vf.
| 12 / 109 |     | Arduino® UNO Q |     |     | Modified: 26/06/2026 |
| -------- | --- | -------------- | --- | --- | -------------------- |

Arduino® UNO Q
|     | Load current |     | Forward drop (Vf) |        |     | Diode dissipation |        |
| --- | ------------ | --- | ----------------- | ------ | --- | ----------------- | ------ |
|     | 1.0 A        |     |                   | 0.35 V |     |                   | 0.35 W |
|     | 1.5 A        |     |                   | 0.37 V |     |                   | 0.56 W |
|     | 2.0 A        |     |                   | 0.39 V |     |                   | 0.78 W |
3.2 Recommended Operating Conditions
Use the limits below to size power sources, define rail tolerances, and plan thermal margin:
| Parameter             |     | Symbol    |     | Minimum | Typical | Maximum | Unit |
| --------------------- | --- | --------- | --- | ------- | ------- | ------- | ---- |
| USB-C input           |     | VBUS_USBC |     | 4.5     | 5.0     | 5.5     | V    |
| DC input              |     | DC_IN     |     | 7.0     | -       | 24.0    | V    |
| 3.3 V system rail     |     | PWR_3P3V  |     | 3.1     | 3.3     | 3.5     | V    |
| Operating temperature |     | T_OP      |     | -10     | -       | 60      | °C   |
Minimum indicates the lowest continuous value for regular operation; brief dips can cause resets or link drops.
Typical is the nominal design point. Maximum must not be exceeded. For DC_IN (7-24 V), select a supply that
comfortably covers the 5 V load and use short cables to reduce voltage drop. The PWR_3P3V range reflects regulator
tolerance and load. The temperature range refers to ambient air near the board, and operating near the limits can
reduce available output current.
3.3 On-Board Voltage Rails
| Voltage Rail |     | Origin / Regulator |     |     |     |     |     |
| ------------ | --- | ------------------ | --- | --- | --- | --- | --- |
5.0 V 5V_SYS Diode OR of USB-C VBUS and 7-24 V buck output (both via Schottky rectifiers)
| 3.8 V PWR_3P8V       |     | Step-down (buck) from 5V_SYS   |                |     |     |     |                      |
| -------------------- | --- | ------------------------------ | -------------- | --- | --- | --- | -------------------- |
| 3.3 V PWR_3P3V       |     | Step-down (buck) from PWR_3P8V |                |     |     |     |                      |
| 1.8 V VREG_L15A_1P8V |     | PM4125 LDO L15A from 5V_SYS    |                |     |     |     |                      |
| 13 / 109             |     |                                | Arduino® UNO Q |     |     |     | Modified: 26/06/2026 |

Arduino® UNO Q
4 Functional Overview
4.1 Pinout
| 14 / 109 | Arduino® UNO Q | Modified: 26/06/2026 |
| -------- | -------------- | -------------------- |

Arduino® UNO Q
4.2 Block Diagram
4.3 Power Supply
UNO Q supports dual power inputs: a USB-C port and a 7-24V DC input. USB-C VBUS and the 5 V output of the 7-24 V
buck are diode-OR combined onto the system 5 V bus (5V_SYS).
5V_SYS supplies the PM4125 PMIC (PMIC1) at USB_IN. The PMIC's L15A LDO provides the 1.8 V rail
(VREG_L15A_1P8V) and powers the SoC I/O banks, ANX7625 DVDD18, Wi-Fi® digital logic, and the on-board level
shifters. The 1.8 V rail is also available on JMISC. From 5V_SYS, a buck generates the PWR_3P8V (3.8 V) reserved for
system design and future features. A second buck generates PWR_3P3V for the STM32U585, the ANX7625 (3.3 V
rails), the Wi-Fi® 3.3 V domain, and the 3.3 V header pins.
A protected P-channel MOSFET (Q2801) can source USB VBUS from 5V_SYS when the board operates as a USB
host/OTG. The VCOIN powers only the real-time clock of the PMIC and does not power the Linux or MCU domains.
The VBAT connects to the PWR_3P8V and is reserved for system design and future features.
15 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
Arduino UNO Q Power Tree
| 16 / 109 | Arduino® UNO Q | Modified: 26/06/2026 |
| -------- | -------------- | -------------------- |

Arduino® UNO Q
5 UI & Indicators
RGB LEDs (Linux-controlled): Two tri-color LEDs are driven by the Qualcomm Dragonwing™ QRB2210
application processor and exposed via /sys/class/leds/.
RGB LED 1 (D27301): channels: red:user → GPIO_41, green:user → GPIO_42, blue:user → GPIO_60.
RGB LED 2 (D27302): channels: red:panic → GPIO_39, green:wlan → GPIO_40, blue:bt → GPIO_47.
By default, RGB LED 2 indicates system status, PANIC, WLAN, and BT, but it can also be user-controlled.
PWM frequency is approximately 2 kHz for smooth color transitions.
RGB LEDs (MCU-controlled): Two tri-color LEDs are driven by the STM32U585.
RGB LED 3 (D27401): LED3_R → PH10, LED3_G → PH11, LED3_B → PH12.
RGB LED 4 (D27402): LED4_R → PH13, LED4_G → PH14, LED4_B → PH15.
The RGB LEDs are active-low, meaning they turn on when driven to logic `0`.
LED matrix (D27001..D27104): 8 × 13 monochrome blue LED matrix (104 pixels) driven by the STM32U585. It
displays the boot logo for approximately 20–30 seconds during Linux startup. Accessing the matrix before
startup completes may interfere with MCU operation.
Power LED (D27201): Green indicator tied to the 3.3 V rail and illuminated whenever the board is powered.
17 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
6 MPU & MCU
An MPU (Microprocessor unit) is a high-performance application processor designed to run a full operating system
and complex software. An MCU (Microcontroller unit) is a small, power-efficient controller focused on fast, precise
timing for I/O and control. UNO Q combines both to pair OS-level compute with responsive, time-critical control on
a single-board board and communicate through Bridge, an RPC layer implemented on both sides.
6.1 Application Processor (MPU)
Qualcomm® Dragonwing™ QRB2210 is a quad-core Arm® Cortex®-A53 running Debian Linux OS. Its I/O operates
at 1.8 V and it handles the high-speed media and Type-C/PD policy.
Voltage domain: 1.8 V for MPU (SoC) GPIO and high-speed interfaces
Drives JMEDIA: MIPI-CSI-2 camera and MIPI-DSI display lanes
Drives 1.8 V MPU GPIO and audio endpoints on JMISC (mixed-voltage header)
USB-C: role switching and PD negotiation (requests 5 V / 3 A)
DisplayPort output via on-board ANX7625 (converts MIPI-DSI to DP Alt-Mode)
6.2 Real-Time Microcontroller (MCU)
STMicroelectronics® STM32U585 is an Arm® Cortex®-M33 running Arduino Core on Zephyr OS. It provides fast,
precise timing for control tasks and 3.3 V I/O headers.
Voltage domain: 3.3 V for GPIO and analog (VREF+ ≈ 3.3 V)
Manages ADC, PWM, CAN, LED matrix, timers
Handles 3.3 V headers: JDIGITAL, JANALOG, JSPI, Qwiic
JMISC handles both domains: 1.8 V MPU lines sit alongside 3.3 V MCU signals (e.g., PSSI, SDMMC1, TRACE, I²C4) and
analog/audio. Please check the voltage levels when attaching carriers or external logic.
18 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
7 Inter-Processor Communication
The Qualcomm® Dragonwing™ QRB2210 (MPU) and the STM32U585 (MCU) communicate through the Arduino
Bridge, a software-based Remote Procedure Call (RPC) layer implemented on both the Linux and MCU sides. Bridge
provides a service-oriented API that allows either processor to expose services for the other to call, while also
supporting one-way notifications for asynchronous events. It manages message routing between processors and
accommodates multiple physical transports. Through its API, Bridge enables type-safe function calls, allowing
microcontroller sketches to invoke Linux services and receive structured responses, or to push data via
notifications.
If a hardware indicator is required for a carrier board or external logic, firmware can dedicate a 1.8V MPU GPIO on
JMISC, or an available JCTL GPIO, as a ready or wake output. This signal can be received on an MCU GPIO through
level-compatible circuitry, such as a level shifter or open-drain configuration with a pull-up resistor. The firmware
defines the exact role of this signal. Alternatively, activity on the selected transport (USB CDC, UART, or SPI) can
serve as a wake source when the MCU is in sleep mode.
MPU GPIO signals operate in the application processor's low-voltage domain (1.8 V). Ensure any connection
to the microcontroller is level-compatible with its I/O voltage rail (3.3 V). For example, use a level shifter or an
open-drain configuration with a pull-up to the microcontroller's I/O rail.
19 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
8 Hardware Acceleration
The UNO Q provides hardware acceleration for both 3D graphics and video encoding/decoding through the
integrated Adreno 702 GPU running at 845 MHz.
8.1 Graphics Acceleration
The Adreno 702 GPU provides hardware-accelerated 3D graphics rendering through open-source Mesa drivers.
Applications can access GPU acceleration via standard graphics APIs, including OpenGL, OpenGL ES, Vulkan, and
OpenCL.
Graphics API Driver Hardware Support Current Driver Version Device Name
| Desktop OpenGL | freedreno | -   | 3.1     | FD702                  |     |
| -------------- | --------- | --- | ------- | ---------------------- | --- |
| OpenGL ES      | freedreno | 3.1 | 3.1     | FD702                  |     |
| Vulkan         | turnip    | 1.1 | 1.0.318 | Turnip Adreno (TM) 702 |     |
| OpenCL         | Mesa      | 2.0 | 2.0     | -                      |     |
The Adreno 702 GPU features unified memory architecture, sharing system RAM with the CPU for data transfer. It
supports 64-bit memory addressing and provides direct rendering capabilities for optimal graphics performance.
| Parameter                      |     |     | Specification                    |     |     |
| ------------------------------ | --- | --- | -------------------------------- | --- | --- |
| Clock Frequency                |     |     | 845 MHz                          |     |     |
| Memory Architecture            |     |     | Unified (shared with system RAM) |     |     |
| Available Video Memory         |     |     | 1740 MB                          |     |     |
| Memory Addressing              |     |     | 64-bit                           |     |     |
| Direct Rendering               |     |     | Yes                              |     |     |
| Maximum 2D Texture Size        |     |     | 16384 × 16384 pixels             |     |     |
| Maximum 3D Texture Size        |     |     | 2048³ voxels                     |     |     |
| Maximum Cube Map Size          |     |     | 16384 × 16384 pixels             |     |     |
| OpenGL Shading Language (GLSL) |     |     | 1.40                             |     |     |
| OpenGL ES Shading Language     |     |     | 3.10 ES                          |     |     |
The Mesa graphics stack provides support for standard OpenGL extensions and features. Applications using
OpenGL, OpenGL ES, or Vulkan will automatically use hardware acceleration without additional configuration.
Standard graphics utilities such as mesa-utils and vulkan-tools work out of the box on the UNO Q.
Note: The OpenGL and Vulkan drivers are available through the freedreno (OpenGL/OpenGL ES) and
turnip (Vulkan) open-source Mesa drivers, providing transparency and community support. While the
Adreno 702 hardware supports Vulkan 1.1, the current driver implementation provides Vulkan 1.0.318. There
are no UNO Q-specific OpenGL or Vulkan examples. However, standard Mesa utilities and examples
from the Mesa project can be used as references.
| 20 / 109 |     |     | Arduino® UNO Q |     | Modified: 26/06/2026 |
| -------- | --- | --- | -------------- | --- | -------------------- |

Arduino® UNO Q
8.2 Video Acceleration
The Adreno 702 GPU includes dedicated hardware video encoders and decoders accessible through the V4L2
(Video4Linux2) API via /dev/video0 and /dev/video1 devices. Hardware acceleration is available for the
following video codecs:
Codec Encoding Decoding GStreamer Element
H.264 (AVC) Yes Yes v4l2h264enc / v4l2h264dec
H.265 (HEVC) Yes Yes v4l2h265enc / v4l2h265dec
VP9 No Yes v4l2vp9dec
The hardware video encoder and decoder offload compression and decompression tasks from the CPU to
dedicated hardware, enabling efficient real-time video processing. This reduces system power consumption and
allows the CPU to focus on application logic. Hardware acceleration is available for resolutions up to 1920×1080
(Full HD), including common formats such as 720p (1280×720).
8.2.1 GStreamer Integration
The recommended approach for accessing hardware video acceleration is through GStreamer, which provides a
high-level pipeline interface to the V4L2 devices. The following GStreamer elements provide hardware-accelerated
video processing:
For H.264 decoding, the following pipeline can be used:
gst-launch-1.0 filesrc location=videos/xxxxx.mp4 \
! qtdemux name=demux demux.video_0 ! queue ! h264parse ! v4l2h264dec \
! videoconvert ! autovideosink
For H.265 decoding, the following pipeline can be used:
gst-launch-1.0 filesrc location=videos/xxxxx.mp4 \
! qtdemux name=demux demux.video_0 ! queue ! h265parse ! v4l2h265dec \
! videoconvert ! autovideosink
For VP9 decoding, the following pipeline can be used:
gst-launch-1.0 filesrc location=videos/xxxxx.webm \
! matroskademux ! queue ! v4l2vp9dec \
! videoconvert ! autovideosink
For H.264 encoding, the following pipeline can be used:
gst-launch-1.0 videotestsrc num-buffers=30 \
! video/x-raw,width=1280,height=720,framerate=30/1 \
! v4l2h264enc ! h264parse ! mp4mux ! filesink location=/tmp/output.mp4
For H.265 encoding, the following pipeline can be used:
gst-launch-1.0 videotestsrc num-buffers=30 \
! video/x-raw,width=1920,height=1080,framerate=30/1 \
! v4l2h265enc ! h265parse ! mp4mux ! filesink location=/tmp/output.mp4
21 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
For concurrent encoding and decoding, the following pipeline can be used:
gst-launch-1.0 -v videotestsrc num-buffers=1000 \
! video/x-raw,format=NV12,width=1280,height=720,framerate=30/1 \
! v4l2h264enc capture-io-mode=4 output-io-mode=2 ! h264parse \
! v4l2h264dec capture-io-mode=4 output-io-mode=2 ! videoconvert \
! autovideosink
Developer Access: The V4L2 video devices are accessible through standard Linux APIs, allowing direct
integration into C/C++ applications using libv4l2 or through higher-level frameworks like GStreamer, FFmpeg,
or OpenCV with V4L2 backend support.
8.3 OpenCL Support
OpenCL 2.0 support is available through the Mesa implementation, allowing general-purpose GPU (GPGPU)
computing for parallel processing tasks, scientific computing, and compute-intensive operations. The Adreno 702's
OpenCL capabilities allow offloading compute-intensive workloads from the CPU to the GPU for improved
performance.
22 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
9 Peripherals
UNO Q Peripherals
JDIGITAL (A2) (JDIGITAL1) / JANALOG (A3) (JANALOG1): 3.3 V GPIO with support for SPI, UART, CAN, PWM, and
ADC inputs. Analog inputs are referenced to VREF+ on the 3.3 V rail. Valid input range is 0 V to VREF+. Some
STM32U585 pads are 5 V-tolerant in digital mode, however when configured as ADC or any analog function
(such as A0 through A5), they are not 5 V-tolerant and must not exceed VDD + 0.3 V. Use external
conditioning like a voltage divider or buffer for higher voltages. For A4/A5 when used as I2C3 (PC1/PC0), use
pull-ups to 3.3 V only. Additionally, ~D3 (PB0) uses a TT-type I/O structure and is 3.6 V-tolerant, it is not 5 V-
tolerant in any mode, including digital.
QWIIC Connector (A4) (QWIIC1): Additional I²C bus (3.3 V logic). It maps as PD13 (I2C4_SDA) and PD12
(I2C4_SCL). It guarantees plug-and-play compatibility with Modulino® nodes and 3rd party sensors and
actuators.
JSPI (A5) (JSPI1): 3.3 V SPI header for peripherals that provides MOSI, MISO, and SCLK signals, with chip-select
available through a GPIO pin on JDIGITAL/JMISC. The pins use STM32U585 FT-type configuration with MISO on
PC2, MOSI on PC3, and SCK on PD1. They are 5 V-tolerant as inputs or in open-drain, while outputs drive 3.3 V.
Add level shifting if a 5 V input threshold or 5 V bidirectional signaling is required. Includes a 5V_SYS power pin.
JMEDIA (B2) (JMEDIA1): Four-lane camera and display signals in the 1.8 V domain (MIPI-CSI-2 and MIPI-DSI).
JMISC (B1) (JMISC): Mixed function header combining 3.3 V MCU signals and 1.8 V MPU signals. It provides
MCU PSSI (parallel camera) bus, SDMMC1 test pins, TRACE, I2C4, MCO/CRS_SYNC, and OPAMP1 analog pins.
Also it breakout out audio (Mic2, Headphone L/R+REF, LineOut P/M, Earpiece P/R, HS_DET) and power rails
(+3V3, +5V_USB, +1V8, VBAT and VCOIN for system use). Observe voltage domains: MCU pins are 3.3 V, MPU
GPIO are 1.8 V.
23 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
JCTL (A1) (JCTL1): Boot-mode pins, reset, and low-power wake signals (1.8 V logic).
SE4 UART is the system console (shell UART). It is separate from application UARTs and should not be repurposed
for user I/O. It operates in the MPU's 1.8 V I/O domain.
Do not use the Qualcomm Dragonwing™ QRB2210 lines reserved for I²C, JMEDIA CCI (Camera Control Interface), or
MI2S0 (I²S audio bus) as general-purpose I/O. These signals are interface-dedicated, operate at 1.8 V, and are
reserved in the Linux device tree. The headers expose them only for those functions.
9.1 JMISC (B1) (JMISC1) - Pin Map
MCU/SoC
| Pin Designation | Domain | Notes |     |
| --------------- | ------ | ----- | --- |
Pin
3.3V
| 1 MCU_PSSI_D0 | PC6 | PSSI D0 |     |
| ------------- | --- | ------- | --- |
MCU
3.3V
| 2 MCU_SDMMC1_CMD | PD2 | SDMMC1 CMD / test |     |
| ---------------- | --- | ----------------- | --- |
MCU
3.3V
| 3 MCU_PSSI_D1 | PC7 | PSSI D1 |     |
| ------------- | --- | ------- | --- |
MCU
3.3V
| 4 MCU_TRACE_CLK | PE2 | Trace clock |     |
| --------------- | --- | ----------- | --- |
MCU
3.3V
| 5 MCU_PSSI_D2 | PC8 | PSSI D2 |     |
| ------------- | --- | ------- | --- |
MCU
3.3V
| 6 MCU_TRACE_D0 | PE3 | Trace data 0 |     |
| -------------- | --- | ------------ | --- |
MCU
3.3V
| 7 MCU_PSSI_D3 | PC9 | PSSI D3 |     |
| ------------- | --- | ------- | --- |
MCU
3.3V
| 8 MCU_TRACE_D2 | PE5 | Trace data 2 |     |
| -------------- | --- | ------------ | --- |
MCU
3.3V
| 9 MCU_PSSI_D4 | PE4 | PSSI D4 |     |
| ------------- | --- | ------- | --- |
MCU
3.3V
| 10 MCU_TRACE_D3 | PE6 | Trace data 3 |     |
| --------------- | --- | ------------ | --- |
MCU
3.3V
| 11 MCU_PSSI_D5 | PI4 | PSSI D5 |     |
| -------------- | --- | ------- | --- |
MCU
3.3V
| 12 MCU_PE7 | PE7 | GPIO |     |
| ---------- | --- | ---- | --- |
MCU
3.3V
| 13 MCU_PSSI_D6 | PI6 | PSSI D6 |     |
| -------------- | --- | ------- | --- |
MCU
3.3V
| 14 MCU_PE8 | PE8 | GPIO |     |
| ---------- | --- | ---- | --- |
MCU
3.3V
| 15 MCU_PSSI_D7 | PI7 | PSSI D7 |     |
| -------------- | --- | ------- | --- |
MCU
3.3V
| 16 MCU_I2C4_SCL | PF14 | I²C4 SCL |     |
| --------------- | ---- | -------- | --- |
MCU
3.3V
| 17 MCU_PSSI_PDCK | PD9 | PSSI clock |     |
| ---------------- | --- | ---------- | --- |
MCU
| 24 / 109 |     | Arduino® UNO Q | Modified: 26/06/2026 |
| -------- | --- | -------------- | -------------------- |

Arduino® UNO Q
MCU/SoC
| Pin Designation |     | Domain Notes |     |
| --------------- | --- | ------------ | --- |
Pin
3.3V
| 18 MCU_I2C4_SDA | PF15 | I²C4 SDA |     |
| --------------- | ---- | -------- | --- |
MCU
3.3V
| 19 MCU_PSSI_RDY | PI5 | PSSI ready |     |
| --------------- | --- | ---------- | --- |
MCU
| 20 MCU_OPAMP1_VOUT | PA3 | Analog OpAmp1 VOUT |     |
| ------------------ | --- | ------------------ | --- |
3.3V
| 21 MCU_PSSI_DE | PD8 | PSSI data enable |     |
| -------------- | --- | ---------------- | --- |
MCU
| 22 MCU_OPAMP1_VINP | PA0 | Analog OpAmp1 VINP |     |
| ------------------ | --- | ------------------ | --- |
3.3V
| 23 MCU_MCO | PA8 | MCU clock out |     |
| ---------- | --- | ------------- | --- |
MCU
| 24 MCU_OPAMP1_VINM | PA1 | Analog OpAmp1 VINM |     |
| ------------------ | --- | ------------------ | --- |
3.3V
| 25 MCU_CRS_SYNC | PA10 | CRS sync |     |
| --------------- | ---- | -------- | --- |
MCU
| 26 GND       | -   | Power Ground         |     |
| ------------ | --- | -------------------- | --- |
| 27 GND       | -   | Power Ground         |     |
| 28 EAR_P_R   | -   | Analog Audio ear P_R |     |
| 29 MIC2_INP  | -   | Analog Mic2 IN+      |     |
| 30 EAR_M_R   | -   | Analog Audio ear M_R |     |
| 31 MIC2_INM  | -   | Analog Mic2 IN−      |     |
| 32 LINEOUT_P | -   | Analog Line out P    |     |
| 33 MIC2_BIAS | -   | Analog Mic2 bias     |     |
| 34 LINEOUT_M | -   | Analog Line out M    |     |
| 35 GND       | -   | Power Ground         |     |
| 36 HPH_L     | -   | Analog Headphone L   |     |
1.8V
| 37 SOC_GPIO_0_SE0 | -   | SoC GPIO 0 (SE0) |     |
| ----------------- | --- | ---------------- | --- |
MPU
| 38 HPH_R | -   | Analog Headphone R |     |
| -------- | --- | ------------------ | --- |
1.8V
| 39 SOC_GPIO_1_SE0 | -   | SoC GPIO 1 (SE0) |     |
| ----------------- | --- | ---------------- | --- |
MPU
| 40 HPH_REF | -   | Analog Headphone REF |     |
| ---------- | --- | -------------------- | --- |
1.8V
| 41 SOC_GPIO_2_SE0 | -   | SoC GPIO 2 (SE0) |     |
| ----------------- | --- | ---------------- | --- |
MPU
| 42 HS_DET | -   | Analog Headset detect |     |
| --------- | --- | --------------------- | --- |
1.8V
| 43 SOC_GPIO_3_SE0 | -   | SoC GPIO 3 (SE0) |     |
| ----------------- | --- | ---------------- | --- |
MPU
| 44 GND | -   | Power Ground |     |
| ------ | --- | ------------ | --- |
1.8V
| 45 SOC_GPIO_86_SE0 | -   | SoC GPIO 86 (SE0) |     |
| ------------------ | --- | ----------------- | --- |
MPU
1.8V
| 46 SOC_GPIO_98 | -   | SoC GPIO 98 |     |
| -------------- | --- | ----------- | --- |
MPU
1.8V
| 47 SOC_GPIO_82_SE0 | -   | SoC GPIO 82 (SE0) |     |
| ------------------ | --- | ----------------- | --- |
MPU
1.8V
| 48 SOC_GPIO_99 | -   | SoC GPIO 99 |     |
| -------------- | --- | ----------- | --- |
MPU
| 25 / 109 |     | Arduino® UNO Q | Modified: 26/06/2026 |
| -------- | --- | -------------- | -------------------- |

Arduino® UNO Q
MCU/SoC
| Pin Designation |     | Domain Notes |     |
| --------------- | --- | ------------ | --- |
Pin
1.8V
| 49 SOC_GPIO_18 | -   | SoC GPIO 18 |     |
| -------------- | --- | ----------- | --- |
MPU
1.8V
| 50 SOC_GPIO_100 | -   | SoC GPIO 100 |     |
| --------------- | --- | ------------ | --- |
MPU
1.8V
| 51 SOC_GPIO_28 | -   | SoC GPIO 28 |     |
| -------------- | --- | ----------- | --- |
MPU
1.8V
| 52 SOC_GPIO_101 | -   | SoC GPIO 101 |     |
| --------------- | --- | ------------ | --- |
MPU
| 53 +3V3 (OUT)    | -   | Power 3.3 V power out           |     |
| ---------------- | --- | ------------------------------- | --- |
| 54 +5V_USB (OUT) | -   | Power 5 V power out             |     |
| 55 +3V3 (OUT)    | -   | Power 3.3 V power out           |     |
| 56 +5V_USB (OUT) | -   | Power 5 V power out             |     |
| 57 +1V8 (IN)     | -   | Power 1.8 V rail in             |     |
| 58 GND           | -   | Power Ground                    |     |
| 59 VCOIN (IN)    | -   | Power System voltage (PMIC RTC) |     |
System voltage (Reserved for system design and future
| 60 VBAT (OUT) | -   | Power |     |
| ------------- | --- | ----- | --- |
features)
Note: SoC GPIO lines on JMISC are interface-dedicated (not maker GPIO). MCU are at 3.3 V logic, MPU are at
1.8 V logic, and audio/mic are analog.
| 26 / 109 |     | Arduino® UNO Q | Modified: 26/06/2026 |
| -------- | --- | -------------- | -------------------- |

Arduino® UNO Q
9.2 JMEDIA (B2) (JMEDIA1) - Pin Map
| Pin Designation            | Domain         | Notes                   |                      |
| -------------------------- | -------------- | ----------------------- | -------------------- |
| 1 GND                      | Power          | Ground                  |                      |
| 2 GND                      | Power          | Ground                  |                      |
| 3 MIPI_DSI0_CLK_M          | MIPI D-PHY     | DSI clock −             |                      |
| 4 MIPI_DSI0_L1_P           | MIPI D-PHY     | DSI lane1 +             |                      |
| 5 MIPI_DSI0_CLK_P          | MIPI D-PHY     | DSI clock +             |                      |
| 6 MIPI_DSI0_L1_M           | MIPI D-PHY     | DSI lane1 −             |                      |
| 7 GND                      | Power          | Ground                  |                      |
| 8 GND                      | Power          | Ground                  |                      |
| 9 MIPI_DSI0_L2_M           | MIPI D-PHY     | DSI lane2 −             |                      |
| 10 MIPI_DSI0_L0_P          | MIPI D-PHY     | DSI lane0 +             |                      |
| 11 MIPI_DSI0_L2_P          | MIPI D-PHY     | DSI lane2 +             |                      |
| 12 MIPI_DSI0_L0_M          | MIPI D-PHY     | DSI lane0 −             |                      |
| 13 GND                     | Power          | Ground                  |                      |
| 14 GND                     | Power          | Ground                  |                      |
| 15 MIPI_DSI0_L3_M          | MIPI D-PHY     | DSI lane3 −             |                      |
| 16 SOC_CAM_MCLK0 (GPIO_20) | 1.8V MPU       | Camera master clock 0   |                      |
| 17 MIPI_DSI0_L3_P          | MIPI D-PHY     | DSI lane3 +             |                      |
| 18 SOC_CAM_MCLK1 (GPIO_21) | 1.8V MPU       | Camera master clock 1   |                      |
| 19 GND                     | Power          | Ground                  |                      |
| 20 GND                     | Power          | Ground                  |                      |
| 21 CSI0_C0_LN0_M           | MIPI D-PHY     | CSI0 data0 −            |                      |
| 22 CCI_I2C_SDA1 (GPIO_29)  | 1.8V MPU       | Camera control I²C SDA1 |                      |
| 23 CSI0_B0_LN0_P           | MIPI D-PHY     | CSI0 data0 +            |                      |
| 24 CCI_I2C_SCL1 (GPIO_30)  | 1.8V MPU       | Camera control I²C SCL1 |                      |
| 25 GND                     | Power          | Ground                  |                      |
| 26 GND                     | Power          | Ground                  |                      |
| 27 CSI0_B1_LN1_M           | MIPI D-PHY     | CSI0 data1 −            |                      |
| 28 CSI1_B2_LN3_P           | MIPI D-PHY     | CSI1 data3 +            |                      |
| 29 CSI0_A1_LN1_P           | MIPI D-PHY     | CSI0 data1 +            |                      |
| 30 CSI1_C2_LN3_M           | MIPI D-PHY     | CSI1 data3 −            |                      |
| 31 GND                     | Power          | Ground                  |                      |
| 32 GND                     | Power          | Ground                  |                      |
| 33 CSI0_A0_CLK_M           | MIPI D-PHY     | CSI0 clock −            |                      |
| 34 CSI1_C1_LN2_P           | MIPI D-PHY     | CSI1 data2 +            |                      |
| 35 CSI0_NC_CLK_P           | MIPI D-PHY     | CSI0 clock +            |                      |
| 36 CSI1_A2_LN2_M           | MIPI D-PHY     | CSI1 data2 −            |                      |
| 37 GND                     | Power          | Ground                  |                      |
| 38 GND                     | Power          | Ground                  |                      |
| 39 CSI0_A2_LN2_M           | MIPI D-PHY     | CSI0 data2 −            |                      |
| 40 CSI1_NC_CLK_P           | MIPI D-PHY     | CSI1 clock +            |                      |
| 27 / 109                   | Arduino® UNO Q |                         | Modified: 26/06/2026 |

Arduino® UNO Q
| Pin Designation           | Domain     | Notes                   |     |
| ------------------------- | ---------- | ----------------------- | --- |
| 41 CSI0_C1_LN2_P          | MIPI D-PHY | CSI0 data2 +            |     |
| 42 CSI1_A0_CLK_M          | MIPI D-PHY | CSI1 clock −            |     |
| 43 GND                    | Power      | Ground                  |     |
| 44 GND                    | Power      | Ground                  |     |
| 45 CSI0_C2_LN3_M          | MIPI D-PHY | CSI0 data3 −            |     |
| 46 CSI1_A1_LN1_P          | MIPI D-PHY | CSI1 data1 +            |     |
| 47 CSI0_B2_LN3_P          | MIPI D-PHY | CSI0 data3 +            |     |
| 48 CSI1_B1_LN1_M          | MIPI D-PHY | CSI1 data1 −            |     |
| 49 GND                    | Power      | Ground                  |     |
| 50 GND                    | Power      | Ground                  |     |
| 51 CCI_I2C_SCL0 (GPIO_23) | 1.8V MPU   | Camera control I²C SCL0 |     |
| 52 CSI1_B0_LN0_P          | MIPI D-PHY | CSI1 data0 +            |     |
| 53 CCI_I2C_SDA0 (GPIO_22) | 1.8V MPU   | Camera control I²C SDA0 |     |
| 54 CSI1_C0_LN0_M          | MIPI D-PHY | CSI1 data0 −            |     |
| 55 GND                    | Power      | Ground                  |     |
| 56 GND                    | Power      | Ground                  |     |
| 57 VIN (IN)               | Power      | 7-24 V input            |     |
| 58 +3V3 (OUT)             | Power      | 3.3 V power out         |     |
| 59 VIN (IN)               | Power      | 7-24 V input            |     |
| 60 +3V3 (OUT)             | Power      | 3.3 V power out         |     |
Note: MIPI CSI/DSI lanes are D-PHY differential pairs and not general-purpose I/O. Control lines (CCI_I2C_*,
SOC_CAM_MCLK*) are 1.8 V MPU domain. VIN on JMEDIA is the raw 7-24 V input (power only).
| 28 / 109 | Arduino® UNO Q |     | Modified: 26/06/2026 |
| -------- | -------------- | --- | -------------------- |

Arduino® UNO Q
9.3 Qwiic (A4) (QWIIC1) - Pin Map
|     | Pin Designation | Net / Function  | Domain | Notes                    |     |     |
| --- | --------------- | --------------- | ------ | ------------------------ | --- | --- |
|     | 1 GND           | Ground          | Power  | -                        |     |     |
|     | 2 +3V3 OUT      | PWR_3P3V        | Power  | Supply for Qwiic devices |     |     |
|     | 3 SDA           | PD13 (I2C4_SDA) | 3.3 V  | -                        |     |     |
|     | 4 SCL           | PD12 (I2C4_SCL) | 3.3 V  | -                        |     |     |
9.4 JSPI (A5) (JSPI1) - Pin Map
|     | Pin Designation | Net / Function  |     | Domain | Notes      |     |
| --- | --------------- | --------------- | --- | ------ | ---------- | --- |
|     | 1 MISO          | PC2 (SPI2_MISO) |     | 3.3 V  | -          |     |
|     | 2 +5V           | 5V_USB_VBUS     |     | Power  | Power only |     |
|     | 3 SCK           | PD1 (SPI2_SCK)  |     | 3.3 V  | -          |     |
|     | 4 MOSI          | PC3 (SPI2_MOSI) |     | 3.3 V  | -          |     |
|     | 5 RESET         | MCU_NRST        |     | 3.3 V  | -          |     |
|     | 6 GND           | Ground          |     | Power  | -          |     |
9.5 JCTL (A1) (JCTL1) - Pin Map
|     | Pin Designation | Net / Function        |     | Domain | Notes           |     |
| --- | --------------- | --------------------- | --- | ------ | --------------- | --- |
|     | 1 GND           | Ground                |     | Power  | -               |     |
|     | 2 USB_BOOT      | Boot strap            |     | 1.8 V  | -               |     |
|     | 3 VOL_DOWN      | GPIO_36               |     | 1.8 V  | GPIO            |     |
|     | 4 SOC_SE4_TX    | Console UART TX (SE4) |     | 1.8 V  | System console  |     |
|     | 5 VOL_UP        | GPIO_96               |     | 1.8 V  | GPIO            |     |
|     | 6 SOC_SE4_RX    | Console UART RX (SE4) |     | 1.8 V  | System console  |     |
|     | 7 GND           | Ground                |     | Power  | -               |     |
|     | 8 PMIC_RESET    | PM4125 reset          |     | 1.8 V  | -               |     |
|     | 9 +1V8 OUT      | VREG_L15A_1P8V        |     | Power  | 1.8 V reference |     |
10 VBUS_DISABLE VBUS power switch disable 1.8 V Controls VBUS path
| 29 / 109 |     |     | Arduino® UNO Q |     |     | Modified: 26/06/2026 |
| -------- | --- | --- | -------------- | --- | --- | -------------------- |

Arduino® UNO Q
9.6 JDIGITAL (A2) (JDIGITAL1) - Pin Map
| Pin Designation | MCU pin | Functions | Domain | Notes |     |
| --------------- | ------- | --------- | ------ | ----- | --- |
- USART1_RX
| 1 D0 | PB7 |     | 3.3 V | UART |     |
| ---- | --- | --- | ----- | ---- | --- |
- TIM4_CH2
- USART1_TX
| 2 D1 | PB6 |     | 3.3 V | UART |     |
| ---- | --- | --- | ----- | ---- | --- |
- TIM4_CH1
| 3 D2 | PB3 | - TIM2_CH2 | 3.3 V | -   |     |
| ---- | --- | ---------- | ----- | --- | --- |
- OPAMP2_OUTPUT
| 4 ~D3 | PB0 |     | 3.3 V | PWM / not 5 V-tolerant |     |
| ----- | --- | --- | ----- | ---------------------- | --- |
- TIM3_CH3
- FDCAN1_TX
| 5 D4 | PA12 |     | 3.3 V | -   |     |
| ---- | ---- | --- | ----- | --- | --- |
- TIM1_ETR
- FDCAN1_RX
| 6 ~D5 | PA11 |     | 3.3 V | PWM |     |
| ----- | ---- | --- | ----- | --- | --- |
- TIM1_CH4
| 7 ~D6  | PB1 | - TIM3_CH4  | 3.3 V | PWM |     |
| ------ | --- | ----------- | ----- | --- | --- |
| 8 D7   | PB2 | - TIM8_CH4N | 3.3 V | -   |     |
| 9 D8   | PB4 | - TIM3_CH1  | 3.3 V | -   |     |
| 10 ~D9 | PB8 | - TIM4_CH3  | 3.3 V | PWM |     |
- SPI2_SS (Chip Select)
| 11 ~D10 | PB9 |     | 3.3 V | PWM |     |
| ------- | --- | --- | ----- | --- | --- |
- TIM4_CH4
- SPI2_MOSI
| 12 ~D11 | PB15 |     | 3.3 V | PWM |     |
| ------- | ---- | --- | ----- | --- | --- |
- TIM1_CH3N
- SPI2_MISO
| 13 D12 | PB14 |     | 3.3 V | -   |     |
| ------ | ---- | --- | ----- | --- | --- |
- TIM1_CH2N
- SPI2_SCK
| 14 D13 | PB13 |     | 3.3 V | -   |     |
| ------ | ---- | --- | ----- | --- | --- |
- TIM1_CH1N
| 15 GND  | -   | - Ground           | Power | -                           |     |
| ------- | --- | ------------------ | ----- | --------------------------- | --- |
| 16 AREF | -   | - Analog reference | -     | Analog ref pin (not a GPIO) |     |
- I2C2_SDA
| 17 D20 | PB11 |     | 3.3 V | -   |     |
| ------ | ---- | --- | ----- | --- | --- |
- TIM2_CH4
- I2C2_SCL
| 18 D21 | PB10 |     | 3.3 V | -   |     |
| ------ | ---- | --- | ----- | --- | --- |
- TIM2_CH3
All JDIGITAL lines are 3.3 V logic. Most pins use an FT-type I/O structure and are 5 V-tolerant as inputs. D3
| 30 / 109 |     | Arduino® UNO Q |     |     | Modified: 26/06/2026 |
| -------- | --- | -------------- | --- | --- | -------------------- |

Arduino® UNO Q
(PB0) uses a TT-type I/O structure and is only 3.6 V-tolerant, do not apply 5 V to this pin in any mode.
9.7 JANALOG (A3) (JANALOG1) - Pin Map
Net / MCU
| Pin Designation |     | Functions | Domain | Notes |
| --------------- | --- | --------- | ------ | ----- |
pin
| 1 BOOT     | MCU_BOOT0 | - Boot strap                         | 3.3 V | -                   |
| ---------- | --------- | ------------------------------------ | ----- | ------------------- |
|            |           | - I/O voltage reference (mirrors 3.3 |       | Output only; do not |
| 2 IOREF    | PWR_3P3V  |                                      | Power |                     |
|            |           | V rail)                              |       | back-feed           |
| 3 RESET    | MCU_NRST  | - MCU reset                          | 3.3 V | -                   |
| 4 +3V3 OUT | PWR_3P3V  | - 3.3 V supply                       | Power | -                   |
+5V USB
| 5   | 5V_USB_VBUS | - 5 V supply (pass-through) | Power | Power only |
| --- | ----------- | --------------------------- | ----- | ---------- |
VBUS
| 6 GND    | GND   | - Ground       | Power | -          |
| -------- | ----- | -------------- | ----- | ---------- |
| 7 GND    | GND   | - Ground       | Power | -          |
| 8 VIN IN | DC_IN | - 7-24 V input | Power | Power only |
- ADC input
|            |     |        | Analog / 3.3 | Direct ADC / not 5 V- |
| ---------- | --- | ------ | ------------ | --------------------- |
| 9 A0 / D14 | PA4 | - DAC0 |              |                       |
|            |     |        | V            | tolerant              |
- TIM2_CH1
- ADC input
|             |     |        | Analog / 3.3 | Direct ADC / not 5 V- |
| ----------- | --- | ------ | ------------ | --------------------- |
| 10 A1 / D15 | PA5 | - DAC1 |              |                       |
|             |     |        | V            | tolerant              |
- TIM3_CH1
- ADC input
Analog / 3.3
| 11 A2 / D16 | PA6 | - OPAMP2_INPUT+ |     |     |
| ----------- | --- | --------------- | --- | --- |
V
- TIM3_CH2
- ADC input
Analog / 3.3
| 12 A3 / D17 | PA7 |     |     | -   |
| ----------- | --- | --- | --- | --- |
V
- OPAMP2_INPUT−
- ADC input
Analog / 3.3
| 13 A4 / D18 | PC1 | - I2C3_SDA |     | -   |
| ----------- | --- | ---------- | --- | --- |
V
- LPTIM1_CH1
- ADC input
Analog / 3.3
| 14 A5 / D19 | PC0 | - I2C3_SCL |     | -   |
| ----------- | --- | ---------- | --- | --- |
V
- LPTIM1_IN1
31 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
A0 (PA4) and A1 (PA5) are direct STM32U585 ADC inputs referenced to VREF+. They are not 5 V-tolerant. Valid
input range is 0-VREF+ (≈3.3 V). The absolute maximum at the pin is VDD + 0.3 V, approximately 3.6 V.
Above this level, the MCU's internal protection diodes begin to conduct. The header also provides 5V_SYS
and PWR_3P3V power pins, which are intended for power supply only. Do not apply 5 V to A0 or A1. IOREF is
connected to the 3.3 V rail (PWR_3P3V) and is provided as a reference/output for shields. It is not to be used
to feed power back into the board.
10 High-Speed Peripherals
USB-C: USB 3.1 with Role-Switching Capabilities. DisplayPort Alt-Mode via ANX7625 DSI-to-DP bridge. The
connector's SuperSpeed differential pairs are shared between DP Alt-Mode and USB 3.1 data. When
DisplayPort Alt-Mode is active, USB data speed is reduced.
Camera: Four-lane MIPI-CSI-2 (1.8 V I/O).
Display: Four-lane MIPI-DSI into ANX7625 for DisplayPort Alt-Mode on USB-C. The same MIPI-DSI signal is also
exposed on the JMEDIA header, the two outputs are multiplexed and not simultaneous. When operating in
Single-Board Computer (SBC) mode, the board supports Full HD (1920 × 1080p) displays with optimal resolution
at 1280 × 720p.
Wireless: Dual-band Wi-Fi® (802.11a/b/g/n/ac) and Bluetooth® 5.1 on a shared module.
32 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
11 Device Operation
11.1 Getting Started - Arduino App Lab
Arduino App Lab [1] is a unified editor that builds and runs projects on both processors of the board. A project is an
App that can include:
A Python® program that runs on the Linux system (Qualcomm Dragonwing™ QRB2210)
An Arduino sketch that runs on the microcontroller (MCU) (STM32U585)
Optional Brick (pre-packaged services such as AI models, web servers, or API clients) that are deployed
alongside the App (runs on the Linux system as well).
Apps use Bridge to exchange data between the Linux side and the microcontroller.
Arduino App Lab can be installed on your PC, or executed directly on the UNO Q in Single-Board Computer mode.
For this setup, the UNO Q's 4GB LPDDR4X variant is recommended to ensure sufficient memory for stable
operation and resource-intensive applications. To use the board:
Launch a ready-to-use example in Arduino App Lab, customize it to your needs, or build a new application from
scratch using the integrated editor.
Press the Run button in Arduino App Lab [1].
The editor builds the Linux component, flashes the MCU sketch, deploys any selected Brick, and starts
everything on the board.
Logs for both sides are available in the editor and you can iterate without leaving Arduino App Lab.
For first time setting up:
1. Install Arduino App Lab [1], launch it, and connect UNO Q, use a USB-C data cable for PC-hosted mode, or
simply power the board for SBC mode.
2. The board will automatically check for updates. If there are any updates available, you will be prompted to
install them. Once the update is finished, the Arduino App Lab[1] will need to be restarted.
3. During the first setup, you will be asked to provide a name and password for the device. You will also be
asked to provide Wi-Fi® credentials for your local network.
4. To test the board, navigate to an example App in the "Examples" section of the Arduino App Lab[1], and
click on the "Run" button in the top right corner. You can also create a new App in the "Apps" section.
5. The status of the App can be monitored in the console tab of the App.
Note: In PC-hosted mode, a USB data connection is required for first-time setup. Afterwards you can use the
Network target over LAN (SSH). In Single-Board Computer (SBC) mode, no USB data link is needed for
setup, just power the board and use the Network target once it joins your network. For peripherals in SBC
mode (keyboard, mouse, USB camera, microphone), use a USB-C dongle with external power delivery
capabilities. When DisplayPort Alt-Mode is active, USB data speed is reduced.
33 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
Use a 5 V / 3 A USB-C source and cable, or power from the 5 V or VIN pins as specified in the input power section
(USB-C is 5 V only / VIN is 7-24 V).
First boot typically takes 20-30 seconds while Linux starts. Wait for the boot LED sequence or the LED-matrix
animation to finish before interacting with the board.
11.2 Bricks
Bricks are modular building blocks in Arduino App Lab that let you extend your application without writing all of
the underlying infrastructure. Each Brick encapsulates ready-made functionality, such as sensor integration, AI
models, databases, or user interfaces, that you can drop into a project. Typical Bricks provide:
An AI model (e.g., object classification or keyword spotting)
A web UI or REST API service
An integration to an external data source
Bricks are deployed alongside the App and managed by the Linux side. The typical workflow is:
1. Create an App in Arduino App Lab.
2. Select any Brick the App should use.
3. Add your Python® code (Linux) and/or your Arduino sketch (MCU).
4. The Brick needs to be imported into your `main.py` file, and initialized following the Brick's API.
5. Press Run to deploy the Linux application, flash the MCU, and launch your App together with its Bricks.
6. The Bridge tool handles data exchange between Linux and MCU.
While an App is bound and running, USB interfaces may be occupied by the system. Use Arduino App Lab [1]
to deploy and monitor. To use external CLI tools over USB, stop the App or disconnect the board.
34 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
11.3 Hello World
Let's program UNO Q with the classic Arduino "Hello World" - the Blink LED example. This helps verify that the board
is correctly connected to Arduino App Lab.
1. Open Arduino App Lab. It starts in the Examples section.
2. If you are not using single-board computer mode, connect UNO Q to your PC.
3. Open Blink LED. Review the example notes to see how the App works.
4. Click Run and wait for the upload to complete.
You should now see the red channel of the built-in RGB LED turn on for one second, then off for one second,
repeatedly. The LED is driven by the STM32U585 microcontroller through the Arduino sketch.
You can start from a blank App or use an existing example. For first-time use, the Hello World example is
recommended to learn the basic structure.
Every time you run an App, the microcontroller sketch is compiled and the Python® application starts on the
Linux system. Depending on complexity, this may take up to a minute.
11.4 How to Check the App Is Running
Open the Console in App Lab. There are three tabs:
Start-up: logs from the launch sequence, including MCU compilation and Linux deployment
Main (Python®): output from the Python® application (print())
Sketch (Microcontroller): serial output from the Arduino sketch (Serial.println())
An App can launch successfully yet still have runtime issues. Check the Python® log for errors. If a sketch
compilation error occurs, launch is aborted.
35 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
11.5 Power Button
UNO Q includes a power button (JBTN1) you can use to reboot the board.
UNO Q Power Button
Long press (≥ 5 s): reboots the Linux system (MPU). This does not cut power to the board.
Note: A long-press reboot restarts the Linux environment and may interrupt running Apps. Save work and
ensure safe shutdown of external processes where applicable. The board boots up automatically when
power is supplied. Pressing the button is not required for normal boot.
11.6 Online Resources
Explore community projects on Project Hub [3], browse the Library Reference [4] for supported APIs, and find
accessories such as Qwiic sensors, UNO Shield and carrier boards in the Arduino Store [5].
36 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
12 Mechanical Information
The board dimension measures 68.58 mm × 53.34 mm, with bottom-side parts kept below 2 mm so the board can
stack onto carrier bases. The outline and hole pattern follows and are compatible with the UNO form factor.
|     | 3 mm | 8.5 mm |     |     |     |
| --- | ---- | ------ | --- | --- | --- |
1 mm
2x 3.01 mm
|     | 10.18 mm | 8.53 mm |     |     |     |
| --- | -------- | ------- | --- | --- | --- |
68.58 mm
|     | 15.24 mm           | 2x 2.54 mm |      |     |     |
| --- | ------------------ | ---------- | ---- | --- | --- |
|     | 2.05 mm 2x 1.02 mm |            | 5 mm |     |     |
0.73 mm
6.4 mm
17.78 mm
3.88 mm
|     |     | 4x R1.6 mm |     |     | 53.34 mm |
| --- | --- | ---------- | --- | --- | -------- |
38.5 mm
2x 2.5 mm
7.62 mm
2x 2.54 mm
2x 3.6 mm x 45°
|     | 13.97 mm |     | 7.43 mm | 2x 1.3 mm |     |
| --- | -------- | --- | ------- | --------- | --- |
12.45 mm
| 37 / 109 |     | Arduino® UNO Q |     |     | Modified: 26/06/2026 |
| -------- | --- | -------------- | --- | --- | -------------------- |

Arduino® UNO Q
中⽂
13
描述
Arduino® UNO Q（以下简称UNO Q）是⼀款单板计算机，Qualcomm® Dragonwing™ QRB2210 微处理器（MPU）、
四核Arm® Cortex®-A53处理器 运⾏Debian Linux操作系统，以及意法半导体STM32U585微控制器（MCU）——该MCU
基于Arm® Cortex®-M33架构，运⾏Zephyr OS上的Arduino核⼼。Linux系统与微控制器通过Arduino的RPC（远程过程
调⽤）库Bridge进⾏通信。这使得微控制器上的Arduino程序能够调⽤Linux服务完成⾼级任务，同时Linux应⽤程序可与微
控制器外设交互，在同⼀项⽬中处理实时操作。
UNO Q 配备嵌⼊式 eMMC 存储（可选 16 GB 或 32 GB）和 LPDDR4X SDRAM（可选 2 GB 或 4 GB），可流畅运⾏ Linux
系统及您的项⽬。该开发板⽀持双频Wi-Fi® 5和Bluetooth® 5.1蓝⽛模块实现⽆线连接，配备⽀持电源输⼊与视频输出的
USB-C®接⼝，并提供兼容Arduino的扩展接⼝，便于通过扩展板、载体板及配件进⾏功能扩展。
UNO Q与Arduino App Lab⽆缝集成，使开发者能够在⼀个环境中同时运⾏Arduino程序、Linux应⽤程序和AI模型。App
Lab既可直接在开发板上运⾏，也可通过连接的电脑运⾏，提供现成的⽰例程序，并⽀持灵活创建定制应⽤程序以满⾜项⽬
需求。
38 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
⽬标领域
原型设计、边缘⼈⼯智能与机器学习、机器视觉、教育、智能设备、机器⼈技术、家庭与建筑⾃动化、游戏
| 39 / 109 | Arduino® UNO Q | Modified: 26/06/2026 |
| -------- | -------------- | -------------------- |

Arduino® UNO Q
⽬录
应⽤⽰例
14
UNO Q融合了具备AI能⼒的Linux处理器与实时微控制器，实现了⾼级计算与确定性控制的完美结合。凭借这种双架构设
计，它兼容⼴泛的⽣态系统，包括Arduino扩展板、载体板、Modulino®节点及第三⽅配件，成为适⽤于多样化应⽤的灵
活平台。
原型设计: 快速实现概念验证，例如基于视觉的检测⼯具、智能⾃助终端或内置连接功能的紧凑型边缘计算机。
教育应⽤: 通过项⽬式学习教授Linux、实时编程、⼈⼯智能及计算机视觉，涵盖科学实验到交互式教育机器⼈等领
域。
机器⼈技术: 融合Linux视觉与MCU驱动电机控制的⾃主配送机器⼈、⼿势跟随伴侣机器⼈及具备视觉反馈的机械臂。
智能消费设备: 搭载双摄像头与GPU加速的DIY智能相机、交互式显⽰屏或AR项⽬。
家居与建筑⾃动化: 配备⼈脸识别功能的智能⻔铃、语⾳控制系统及个性化⽓候控制中⼼。
游戏领域: 复古主机模拟器、定制街机柜，或通过⼿势控制、⾯部追踪及实时反馈增强游戏体验。
40 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
特点
15
15.1 UNO Q 型号
UNO Q 提供两种型号：
ABX00162：2 GB 内存，16 GB 板载存储
ABX00173：4 GB 内存，32 GB 板载存储
15.2 ⼀般规格概述
15.2.1 处理器与内存
⼦系统 详细信息
- Qualcomm Dragonwing™ QRB2210 - 系统级芯⽚ (SoC) (MPU) (SOC1): 4 × Arm Cortex-A53 @ 2.0
GHz, 64位
- Adreno 702 GPU @ 845 MHz 3D图形处理
主MPU
- Dual ISPs: 13 MP + 13 MP 或 25 MP @ 30 fps
- Debian操作系统（上游⽀持）
- I/O：USB 3.1接⼝⽀持USB连接器⻆⾊切换功能，SDIO 3.0，4通道MIPI-CSI-2及4通道MIPI-DSI
实时时钟 - ST STM32U585 (MCU) (MCU1)，Arm Cortex-M33 最⾼160 MHz
MCU
- Zephyr OS上的Arduino核⼼
41 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
⼦系统 详细信息
- 2 MB闪存，786 kB SRAM
- eMMC 16或32 GB选项（EMMC1）⽤于操作系统/数据存储
系统内存
- LPDDR4X 2GB或4 GB选项（单通道，32位）（DRAM1）
Qualcomm Dragonwing™ QRB2210 I/O⼯作电压为1.8V。该MPU驱动JMEDIA上的MIPI-CSI-2摄像头接⼝与MIPI-DSI显⽰
接⼝，同时通过JMISC引出1.8V MPU（SoC）GPIO及⾳频端点。JMISC为混合电压接⼝，除1.8V MPU线路外，同时承载
3.3V MCU信号及模拟⾳频。显⽰端⼝视频由板载ANX7625提供，该芯⽚将MPU的MIPI-DSI信号转换为USB-C接⼝的
DisplayPort替代模式。STM32U585芯⽚管理ADC、PWM、CAN、LED矩阵及3.3V接⼝（JDIGITAL、JANALOG、JSPI和
Qwiic）。
15.2.2 连接性与媒体
<<<<<<< PXCT-1634-UNO-Q-Zh+PT
⼦系统 详细信息
- WCBN3536A（Qualcomm WCN3980）（U2901）
⽆线模块
- Wi-Fi® 5 802.11a/b/g/n/ac（双频）+ Bluetooth® 5.1
- 具备⻆⾊切换功能的USB 3.1
USB-C 接⼝ (JUSB1)
- 通过ANX7625 DSI转DP桥接器实现DisplayPort替代模式
（U3001）
(Type-C接⼝的超⾼速差分对专⽤于DP替代模式)
- USB电源传输协议仅⽀持5V/3A供电协议（不⽀持更⾼电
42 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
⼦系统 详细信息
压配置⽂件）
- VBUS负载开关/背驱动保护（Q2801）
⽆线模块采⽤SDIO传输Wi-Fi®数据，通过UART控制Bluetooth®蓝⽛模块功能，并共享PCB天线。
15.2.3 扩展与头
接⼝ (连接器) 电压与引脚数量 详细信息
- ⾼速摄像头/显⽰通道（MIPI DSI、CSI）
- 摄像头控制总线（CCI I2C）-
JMEDIA
1.8 V 信号, 60 引脚
(JMEDIA1)
专⽤接⼝，⾮通⽤GPIO- 摄像头时钟（SOC_CAM_MCLK0/1）
- 同时承载电源轨（+3V3 OUT、VIN IN）及地线（GND）
- 混合GPIO和SDIO
- MCU外设：SDMMC1、TRACE、PSSI（并⾏摄像头）、I2C4、
MCO/CRS_SYNC、运算放⼤器1引脚
- ⾳频端点： ⻨克⻛2输⼊/负反馈/偏置、⽿机L/R+参考、线路输出
JMISC (JMISC1) 混合 1.8 V / 3.3 V, 60 引脚
P/M、听筒P/R、⽿机检测器 HS_DET
- MPU（SoC）GPIO银⾏（SE0）⼯作于1.8V
- 同时承载电源轨（+5V USB输出、+3.3V输出、+1.8V输出、电池电压
输出、硬币电压输⼊）及地线 (GND)
43 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
| 接⼝ (连接器) | 电压与引脚数量 | 详细信息 |     |
| -------- | ------- | ---- | --- |
- SE4 UART控制台
- 强制USB启动输⼊
| JCTL (JCTL1) | 1.8 V, 10 引脚 | - PMIC复位输⼊ |     |
| ------------ | ------------ | ---------- | --- |
- VBUS电源开关禁⽤
- 1.8V电源轨及接地
| JDIGITAL | 3.3 V, 18 引脚 | - ⽤于SPI、I2C、UART、PWM、CAN的数字I/O |     |
| -------- | ------------ | ------------------------------ | --- |
(JDIGITAL1)
- 模拟I/O
JANALOG
3.3 V, 14 引脚
(JANALOG1)
- ADC通道及基准电压
3.3 V 数字逻辑电压参考, 6 - 专⽤SPI：MOSI、MISO、SCLK- MCU复位（NRST）- 接地- 5V VBUS
JSPI (JSPI1)
|     | 引脚 + 5 V VBUS | （USB供电）          |     |
| --- | ------------- | ---------------- | --- |
|     | 3.3 V, 4 引脚   | - I2C（Qwiic⽣态系统） |     |
Qwiic (QWIIC1)
15.3 相关产品
通过JDIGITAL和JANALOG实现的Arduino UNO扩展板
兼容UNO Q的载体板
全规格24针USB-C线缆
具备外接电源传输功能的USB-C转接头
| 44 / 109 |     | Arduino® UNO Q | Modified: 26/06/2026 |
| -------- | --- | -------------- | -------------------- |

Arduino® UNO Q
额定值
16
16.1 输⼊电源
UNO Q Input Methods
| 源电流         |     | ⼯作电压   |     | 最⼤限值    | 连接器                     |     |
| ----------- | --- | ------ | --- | ------- | ----------------------- | --- |
| USB-C VBUS  |     | 5 V    |     | ⾼达3 A 位 | USB-C 连接器               |     |
| VIN (DC IN) |     | 7-24 V |     |         | - JMEDIA, JANALOG (VIN) |     |
| 5 V 引脚      |     | 5 V    |     | ⾼达3 A 位 | JANALOG                 |     |
UNO Q⽀持双电源输⼊：USB-C接⼝和7-24V直流输⼊。通过USB电源传输协议时，仅请求5V/3A供电协议，不请求更⾼电
压的PD配置⽂件。请使⽤额定5V/3A的电源线和线缆，以避免在⽆线传输突发或显⽰初始化等短时活动⾼峰期间出现⽋压
情况。也可通过JANALOG接头上的5V引脚，使⽤稳压外部5V直流电源为电路板供电。
USB-C VBUS与7-24V降压稳压器的5V输出经⼆极管或⻔组合接⼊系统5V总线（5V_SYS）。设计从5V_SYS衍⽣出3.8V预稳
压节点，进⽽⽣成3.3V电源。由5V_SYS供电的PMIC则衍⽣出1.8V电源轨。
反极性保护：经直流输⼊端施加-24V电压验证。本器件仅在正确极性条件下保证⼯作特性。正常使⽤时请勿施加反向电
压。
肖特基或路径：从降压输出到5V_SYS的正向电压降测量如下（JANALOG VIN注⼊，Rigol DP832电源串联，Keithley
DMM6500测量，8542B有源负载）。功耗按P = I × Vf计算。
|          | 负载电流  |     |                |     | 正向压降 (Vf) | ⼆极管功耗                |
| -------- | ----- | --- | -------------- | --- | --------- | -------------------- |
|          | 1.0 A |     |                |     | 0.35 V    | 0.35 W               |
|          | 1.5 A |     |                |     | 0.37 V    | 0.56 W               |
| 45 / 109 |       |     | Arduino® UNO Q |     |           | Modified: 26/06/2026 |

Arduino® UNO Q
|     | 负载电流  |     | 正向压降 (Vf) |        |     |     | ⼆极管功耗  |
| --- | ----- | --- | --------- | ------ | --- | --- | ------ |
|     | 2.0 A |     |           | 0.39 V |     |     | 0.78 W |
16.2 建议运⾏条件
使⽤以下限制来确定电源规格、定义电源轨容差并规划热余量：
| 参数        | 符号        | 最⼩值 |     | 输出功率典型值 | 最⼤限值 |     | 单位  |
| --------- | --------- | --- | --- | ------- | ---- | --- | --- |
| USB-C 输⼊  | VBUS_USBC | 4.5 |     | 5.0     | 5.5  |     | V   |
| DC 输⼊     | DC_IN     | 7.0 |     | -       | 24.0 |     | V   |
| 3.3 V 电源轨 | PWR_3P3V  | 3.1 |     | 3.3     | 3.5  |     | V   |
| ⼯作温度      | T_OP      |     |     |         |      |     |     |
|           |           | -10 |     | -       | 60   |     | °C  |
2最⼩值表⽰常规操作的最低持续值；短暂跌压可能导致重置或链路中断。典型值为设计标称点。最⼤值不可逾越。对于
DC_IN（7-24 V），应选⽤能轻松满⾜5 V负载需求的电源，并使⽤短电缆以减少压降。PWR_3P3V范围反映稳压器容差与负
载特性。温度范围指电路板附近环境空⽓温度，在临界值附近运⾏可能降低可⽤输出电流。
16.3 板载电压轨
| ⼯作电压 电源轨             | 原点 / 调节器                                |                |     |     |     |                      |     |
| -------------------- | --------------------------------------- | -------------- | --- | --- | --- | -------------------- | --- |
| 5.0 V 5V_SYS         | USB-C VBUS与7-24V降压输出（均通过肖特基整流器）的⼆极管或⻔电路 |                |     |     |     |                      |     |
| 3.8 V PWR_3P8V       | 降压电路（降压型）从5V_SYS供电                      |                |     |     |     |                      |     |
| 3.3 V PWR_3P3V       | 降压电路（降压型）从PWR_3P8V供电                    |                |     |     |     |                      |     |
| 1.8 V VREG_L15A_1P8V | PM4125 LDO L15A 从5V_SYS供电               |                |     |     |     |                      |     |
| 46 / 109             |                                         | Arduino® UNO Q |     |     |     | Modified: 26/06/2026 |     |

Arduino® UNO Q
功能概述
17
17.1 引脚布局
| 47 / 109 | Arduino® UNO Q | Modified: 26/06/2026 |
| -------- | -------------- | -------------------- |

Arduino® UNO Q
17.2 ⽅框图
17.3 电源
UNO Q⽀持双电源输⼊：USB-C端⼝和7-24V直流输⼊。 USB-C VBUS与7-24V降压稳压器的5V输出通过⼆极管或⻔组合接
⼊系统5V总线（5V_SYS）。
5V_SYS通过USB_IN接⼝为PM4125电源管理集成电路(PMIC1)供电。 该PMIC的L15A低压差稳压器提供1.8V电源轨
（VREG_L15A_1P8V），为SoC I/O总线、ANX7625的DVDD18引脚、Wi-Fi®数字逻辑电路及板载电平转换器供电。1.8 V电
源轨也可通过JMISC接⼝获取。 由5V_SYS供电的降压电路⽣成PWR_3P8V (3.8 V)电源，该电源专⽤于系统设计及未来
功能扩展。 第⼆个降压电路⽣成PWR_3P3V，为STM32U585、ANX7625（3.3V电源轨）、Wi-Fi® 3.3V域及3.3V接头引脚供
电。
当板卡作为USB主机/OTG运⾏时，受保护的P沟道MOSFET（Q2801）可从5V_SYS为USB VBUS供电。VCOIN仅为PMIC的
实时时钟供电，不为Linux或MCU域供电。VBAT 连接到 PWR_3P8V，该引脚保留⽤于系统设计和未来功能扩展。
48 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
Arduino UNO Q Power Tree
| 49 / 109 | Arduino® UNO Q | Modified: 26/06/2026 |
| -------- | -------------- | -------------------- |

Arduino® UNO Q
⽤⼾界⾯与指⽰器
18
RGB LED(Linux控制): 两颗三⾊LED由Qualcomm Dragonwing™ QRB2210应⽤处理器驱动，并通
过/sys/class/leds/路径暴露。
RGB LED 1 (D27301): 通道配置：red:user → GPIO_41，green:user → GPIO_42，blue:use →
GPIO_60。
RGB LED 2 (D27302): 通道配置：red:panic → GPIO_39，green:wlan → GPIO_40，blue:bt →
GPIO_47。
默认情况下，RGB LED 2 指⽰系统状态、PANIC、WLAN 和 BT，但也可由⽤⼾控制。PWM 频率约为 2 kHz，以实
现平滑的⾊彩过渡。
RGB LED (MCU控制): 两个三⾊LED由STM32U585驱动。
RGB LED 3 (D27401): LED3_R → PH10, LED3_G → PH11, LED3_B → PH12。
RGB LED 4 (D27402): LED4_R → PH13, LED4_G → PH14, LED4_B → PH15。
RGB LED为低电平有效，即逻辑`0`时点亮。
LED矩阵 (D27001..D27104): 由STM32U585驱动的8×13单⾊蓝⾊LED矩阵（104像素）。在Linux启动过程中，该矩阵
会显⽰启动徽标约20–30秒。启动完成前访问该矩阵可能⼲扰MCU运⾏。
电源指⽰灯 (D27201): 绿⾊指⽰灯连接⾄3.3V电源轨，当电路板通电时始终亮起。
50 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
19 MPU & MCU
MPU（微处理器单元）是⼀种⾼性能应⽤处理器，专为运⾏完整操作系统和复杂软件⽽设计。MCU（微控制器单元）则是
⼩型节能控制器，专注于实现I/O与控制的快速精准时序。UNO Q将⼆者融合，在单板上实现操作系统级计算与响应迅速的
时序控制，并通过双向实现的RPC层Bridge进⾏通信。
19.1 应⽤处理器（MPU）
Qualcomm® Dragonwing™ QRB2210是⼀款搭载Debian Linux操作系统的四核Arm® Cortex®-A53处理器。其I/O接⼝⼯
作电压为1.8V，可处理⾼速媒体传输及Type-C/PD电源管理策略。
电压域：1.8 V 供电（⽤于 SoC 的 MPU GPIO 及⾼速接⼝）
驱动 JMEDIA：MIPI-CSI-2 相机通道与 MIPI-DSI 显⽰通道
驱动 1.8 V MPU GPIO 及 JMISC（混合电压接⼝）上的⾳频端点
USB-C：⻆⾊切换与 PD 协商（请求 5 V / 3 A）
通过板载ANX7625实现DisplayPort输出（将MIPI-DSI转换为DP替代模式）
19.2 实时微控制器（MCU）
意法半导体® STM32U585是⼀款基于Arm® Cortex®-M33架构的微控制器，在Zephyr OS系统上运⾏Arduino核⼼。它为
控制任务提供快速精准的定时功能，并配备3.3 V I/O接⼝。
电压域：GPIO和模拟信号为3.3 V (VREF+ ≈ 3.3 V)
管理ADC、PWM、CAN、LED矩阵、定时器
⽀持3.3 V接⼝：JDIGITAL、JANALOG、JSPI、Qwiic
JMISC同时处理两个电压域：1.8 V MPU线路与3.3 V MCU信号（如PSSI、SDMMC1、TRACE、I2C4）及模拟/⾳频信号并
⾏。连接载板或外部逻辑电路时，请务必核查电压等级。
处理器间通信
20
Qualcomm® Dragonwing™ QRB2210（MPU）与 STM32U585（MCU）通过 Arduino Bridge 进⾏通信，该软件层在
Linux 和 MCU 两端均实现了基于软件的远程过程调⽤（RPC）。该桥接器提供⾯向服务的API，使任⼀处理器都能为另⼀处
理器暴露可调⽤的服务，同时⽀持异步事件的单向通知。它管理处理器间的消息路由，并兼容多种物理传输⽅式。通过其
API，桥接器实现类型安全的函数调⽤，允许微控制器程序调⽤Linux服务并接收结构化响应，或通过通知推送数据。
若载板或外部逻辑需要硬件指⽰器，固件可将JMISC上的1.8V MPU GPIO或JCTL的可⽤GPIO指定为就绪/唤醒输出。该信号
可通过电平兼容电路（如电平转换器或带上拉电阻的开漏配置）接收到MCU GPIO端⼝。固件将定义该信号的具体功能。
另⼀⽅案是：当MCU处于睡眠模式时，选定传输通道（USB CDC、UART或SPI）的活动状态可作为唤醒源。
MPU GPIO信号在应⽤处理器的低电压域（1.8 V）内⼯作。确保与微控制器之间的任何连接均与其I/O电压轨（3.3
V）电平兼容。例如，可采⽤电平转换器或开漏配置，并通过上拉电阻连接⾄微控制器的I/O电压轨。
51 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
硬件加速
21
UNO Q通过集成Adreno 702 GPU（运⾏频率845 MHz）为3D图形和视频编解码提供硬件加速。
21.1 图形加速
Adreno 702 GPU通过开源Mesa驱动程序提供硬件加速的3D图形渲染。应⽤程序可通过标准图形API（包括OpenGL、
OpenGL ES、Vulkan和OpenCL）访问GPU加速功能。
| 图形API          | 驱动程序      | 硬件⽀持 | 当前驱动程序版本 | 设备名称                   |     |
| -------------- | --------- | ---- | -------- | ---------------------- | --- |
| Desktop OpenGL | freedreno | -    | 3.1      | FD702                  |     |
| OpenGL ES      | freedreno | 3.1  | 3.1      | FD702                  |     |
| Vulkan         | turnip    | 1.1  | 1.0.318  | Turnip Adreno (TM) 702 |     |
| OpenCL         | Mesa      | 2.0  | 2.0      | -                      |     |
Adreno 702 GPU采⽤统⼀内存架构，与CPU共享系统RAM进⾏数据传输。它⽀持64位内存寻址，并提供直接渲染能⼒以
实现最佳图形性能。
| 参数   |     |     | 规格             |     |     |
| ---- | --- | --- | -------------- | --- | --- |
| 时钟频率 |     |     | 845 MHz        |     |     |
| 内存架构 |     |     | 统⼀内存（与系统RAM共享） |     |     |
| 可⽤显存 |     |     | 1740 MB        |     |     |
内存寻址
64-bit
| 直接渲染             |     |     | 是                |     |     |
| ---------------- | --- | --- | ---------------- | --- | --- |
| 最⼤2D纹理尺⼨         |     |     | 16384 × 16384 像素 |     |     |
| 最⼤3D纹理尺⼨         |     |     | 20483 体素         |     |     |
| 最⼤⽴⽅体贴图尺⼨        |     |     | 16384 × 16384 像素 |     |     |
| OpenGL着⾊语⾔（GLSL） |     |     | 1.40             |     |     |
| OpenGL ES着⾊语⾔    |     |     | 3.10 ES          |     |     |
Mesa图形栈⽀持标准的OpenGL扩展功能。使⽤OpenGL、OpenGL ES或Vulkan的应⽤程序将⾃动启⽤硬件加速，⽆需额
外配置。标准图形⼯具如mesa-utils和vulkan-tools在UNO Q上开箱即⽤。
注:OpenGL 和 Vulkan 驱动程序可通过开源 Mesa 驱动程序 freedreno (⽀持 OpenGL/OpenGL ES) 和 turnip (⽀
持 Vulkan) 获取，这些驱动程序具有透明性并获得社区⽀持。尽管 Adreno 702 硬件⽀持 Vulkan 1.1，但当前驱动
程序实现仅提供 Vulkan 1.0.318 版本。⽬前尚⽆针对 UNO Q 平台的 OpenGL 或 Vulkan ⽰例代码。但可参考
Mesa 项⽬提供的标准 Mesa ⼯具及⽰例代码。
| 52 / 109 |     | Arduino® UNO Q |     |     | Modified: 26/06/2026 |
| -------- | --- | -------------- | --- | --- | -------------------- |

Arduino® UNO Q
21.2 视频加速
Adreno 702 GPU 包含专⽤硬件视频编解码器，可通过 V4L2 (Video4Linux2)API 经由 /dev/video0 和
/dev/video1 设备访问。以下视频编解码器⽀持硬件加速：
编解码器 编码 解码 GStreamer元素
H.264 (AVC) 是 是 v4l2h264enc / v4l2h264dec
H.265 (HEVC) 是 是 v4l2h265enc / v4l2h265dec
VP9 没有 是 v4l2vp9dec
硬件视频编解码器将压缩与解压缩任务从CPU卸载⾄专⽤硬件，从⽽实现⾼效的实时视频处理。这既降低了系统功耗，⼜
使CPU能够专注于应⽤逻辑。硬件加速⽀持最⾼1920×1080（全⾼清）分辨率，涵盖720p（1280×720）等常⻅格式。
21.2.1 GStreamer集成
访问硬件视频加速的推荐⽅案是通过GStreamer实现，该框架为V4L2设备提供了⾼级管道接⼝。以下GStreamer组件⽀持
硬件加速视频处理：
H.264解码可采⽤以下管道：
gst-launch-1.0 filesrc location=videos/xxxxx.mp4 \
! qtdemux name=demux demux.video_0 ! queue ! h264parse ! v4l2h264dec \
! videoconvert ! autovideosink
H.265解码可采⽤以下管道：
gst-launch-1.0 filesrc location=videos/xxxxx.mp4 \
! qtdemux name=demux demux.video_0 ! queue ! h265parse ! v4l2h265dec \
! videoconvert ! autovideosink
VP9解码可采⽤以下管道：
gst-launch-1.0 filesrc location=videos/xxxxx.webm \
! matroskademux ! queue ! v4l2vp9dec \
! videoconvert ! autovideosink
对于H.264编码，可使⽤以下处理流程：
gst-launch-1.0 videotestsrc num-buffers=30 \
! video/x-raw,width=1280,height=720,framerate=30/1 \
! v4l2h264enc ! h264parse ! mp4mux ! filesink location=/tmp/output.mp4
对于H.265编码，可使⽤以下处理流程：
gst-launch-1.0 videotestsrc num-buffers=30 \
! video/x-raw,width=1920,height=1080,framerate=30/1 \
! v4l2h265enc ! h265parse ! mp4mux ! filesink location=/tmp/output.mp4
对于并发编码与解码，可以采⽤以下管道：
53 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
gst-launch-1.0 -v videotestsrc num-buffers=1000 \
! video/x-raw,format=NV12,width=1280,height=720,framerate=30/1 \
! v4l2h264enc capture-io-mode=4 output-io-mode=2 ! h264parse \
! v4l2h264dec capture-io-mode=4 output-io-mode=2 ! videoconvert \
! autovideosink
开发者访问：V4L2视频设备可通过标准Linux API访问，⽀持直接集成⾄使⽤libv4l2的C/C++应⽤程序，或通过具备
V4L2后端⽀持的⾼级框架（如GStreamer、FFmpeg或OpenCV）进⾏集成。
21.3 OpenCL⽀持
通过Mesa实现⽀持OpenCL 2.0，可为并⾏处理任务、科学计算及计算密集型操作提供通⽤GPU（GPGPU）计算能⼒。
Adreno 702的OpenCL功能可将计算密集型⼯作负载从CPU卸载⾄GPU，从⽽提升性能表现。
54 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
外设
22
UNO Q Peripherals
JDIGITAL (A2) (JDIGITAL1) / JANALOG (A3) (JANALOG1)： 3.3 V GPIO，⽀持 SPI、UART、CAN、PWM 和 ADC 输
⼊。模拟输⼊以 3.3 V 电源轨上的 VREF+ 为基准。有效输⼊范围为 0 V ⾄ VREF+。部分 STM32U585 引脚在数字模式
下可耐受 5 V 电压，但当配置为 ADC 或任何模拟功能（如 A0 ⾄ A5）时，则不耐受 5 V 电压，且电压不得超过 VDD +
0.3 V。若需处理更⾼电压，请使⽤分压器或缓冲器等外部调理电路。当 A4/A5 ⽤作 I2C3（PC1/PC0）时，仅可使⽤
上拉⾄ 3.3 V。此外，**~D3 (PB0)** 采⽤ TT 型 I/O 结构且耐受 3.6 V，但在任何模式下（包括数字模式）均不耐受 5
V。
QWIIC连接器（A4）(QWIIC1): 额外的I2C总线（3.3V逻辑）。其映射为PD13（I2C4_SDA 和 **PD12(I2C4_SCL)**。
确保与Modulino®节点及第三⽅传感器和执⾏器的即插即⽤兼容性。
JSPI (A5) (JSPI1): 3.3 V SPI外设接⼝，提供MOSI、MISO和SCLK信号，芯⽚选通信号通过JDIGITAL/JMISC上的GPIO引
脚实现。引脚采⽤ STM32U585 FT 型配置：MISO 在 PC2，MOSI 在 PC3，SCK 在 PD1。输⼊模式或开漏状态下可耐
受 5 V 电压，输出驱动 3.3 V。若需 5 V 输⼊阈值或 5 V 双向信号传输，请添加电平转换器。包含 5V_SYS 电源引脚。
JMEDIA (B2) (JMEDIA1): 四通道摄像头与显⽰信号，⼯作于1.8V电压域（MIPI-CSI-2和MIPI-DSI）。
JMISC (B1) (JMISC): 混合功能接⼝，整合3.3V MCU信号与1.8V MPU信号。提供MCU PSSI（并⾏摄像头）总线、
SDMMC1测试引脚、TRACE、I2C4、MCO/CRS_SYNC及OPAMP1模拟引脚。同时引出⾳频接⼝（⻨克⻛2、⽿机
L/R+参考电平、线路输出P/M、听筒P/R、⽿机检测HS_DET）及电源轨（+3V3、+5V_USB、+1V8、系统⽤VBAT和
VCOIN）。注意电压域：MCU引脚为3.3V，MPU通⽤输⼊输出为1.8V。
JCTL (A1) (JCTL1): 启动模式引脚、复位信号及低功耗唤醒信号（1.8V逻辑电平）。
SE4 UART是系统控制台（shell UART）。它与应⽤程序UART独⽴，不应⽤于⽤⼾I/O。该接⼝运⾏于MPU的1.8V I/O
域。
55 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
请勿将 Qualcomm Dragonwing™ QRB2210专⽤于I2C、JMEDIA CCI（相机控制接⼝）或MI2S0（I2S⾳频总线）的线路
⽤作通⽤输⼊输出。这些信号为专⽤接⼝，⼯作电压为1.8V，并在Linux设备树中被保留。接头仅为实现上述功能⽽暴露这
些信号。
22.1 JMISC (B1) (JMISC1) - 引脚功能概述
| 引脚 名称         | MCU/SoC 引脚 | 域名       | 注释      |     |
| ------------- | ---------- | -------- | ------- | --- |
| 1 MCU_PSSI_D0 | PC6        | 3.3V MCU | PSSI D0 |     |
SDMMC1 CMD / 测试
| 2 MCU_SDMMC1_CMD | PD2 | 3.3V MCU |         |     |
| ---------------- | --- | -------- | ------- | --- |
| 3 MCU_PSSI_D1    | PC7 | 3.3V MCU | PSSI D1 |     |
| 4 MCU_TRACE_CLK  | PE2 | 3.3V MCU | 跟踪时钟    |     |
| 5 MCU_PSSI_D2    | PC8 | 3.3V MCU | PSSI D2 |     |
| 6 MCU_TRACE_D0   | PE3 | 3.3V MCU | 跟踪数据 0  |     |
| 7 MCU_PSSI_D3    | PC9 | 3.3V MCU | PSSI D3 |     |
| 8 MCU_TRACE_D2   | PE5 | 3.3V MCU | 跟踪数据 2  |     |
| 9 MCU_PSSI_D4    | PE4 | 3.3V MCU | PSSI D4 |     |
跟踪数据 3
| 10 MCU_TRACE_D3 | PE6  | 3.3V MCU |          |     |
| --------------- | ---- | -------- | -------- | --- |
| 11 MCU_PSSI_D5  | PI4  | 3.3V MCU | PSSI D5  |     |
| 12 MCU_PE7      | PE7  | 3.3V MCU | GPIO     |     |
| 13 MCU_PSSI_D6  | PI6  | 3.3V MCU | PSSI D6  |     |
| 14 MCU_PE8      | PE8  | 3.3V MCU | GPIO     |     |
| 15 MCU_PSSI_D7  | PI7  | 3.3V MCU | PSSI D7  |     |
| 16 MCU_I2C4_SCL | PF14 | 3.3V MCU | I2C4 SCL |     |
PSSI 时钟
| 17 MCU_PSSI_PDCK | PD9  | 3.3V MCU |          |     |
| ---------------- | ---- | -------- | -------- | --- |
| 18 MCU_I2C4_SDA  | PF15 | 3.3V MCU | I2C4 SDA |     |
PSSI 就绪
| 19 MCU_PSSI_RDY | PI5 | 3.3V MCU |     |     |
| --------------- | --- | -------- | --- | --- |
模拟
| 20 MCU_OPAMP1_VOUT | PA3 |          | OpAmp1 VOUT |     |
| ------------------ | --- | -------- | ----------- | --- |
| 21 MCU_PSSI_DE     | PD8 | 3.3V MCU | PSSI数据启⽤    |     |
| 22 MCU_OPAMP1_VINP | PA0 | 模拟       | OpAmp1 VINP |     |
| 23 MCU_MCO         | PA8 | 3.3V MCU | MCU时钟输出     |     |
模拟
| 24 MCU_OPAMP1_VINM | PA1 |     | OpAmp1 VINM |     |
| ------------------ | --- | --- | ----------- | --- |
CRS同步
| 25 MCU_CRS_SYNC | PA10 | 3.3V MCU |          |     |
| --------------- | ---- | -------- | -------- | --- |
|                 |      | 电源       | 接地       |     |
| 26 GND          | -    |          |          |     |
| 27 GND          | -    | 电源       | 接地       |     |
| 28 EAR_P_R      | -    | 模拟       | ⾳频⽿机P_R  |     |
| 29 MIC2_INP     | -    | 模拟       | Mic2 IN+ |     |
模拟
| 30 EAR_M_R | -   |     | Audio ear M_R |     |
| ---------- | --- | --- | ------------- | --- |
模拟
| 31 MIC2_INM  | -   |                | Mic2 IN− |                      |
| ------------ | --- | -------------- | -------- | -------------------- |
|              |     | 模拟             | 线路输出P    |                      |
| 32 LINEOUT_P | -   |                |          |                      |
|              |     | 模拟             | ⻨克⻛2偏置   |                      |
| 33 MIC2_BIAS | -   |                |          |                      |
| 34 LINEOUT_M | -   | 模拟             | 线路输出M    |                      |
| 35 GND       | -   | 电源             | 接地       |                      |
| 36 HPH_L     | -   | 模拟             | ⽿机L      |                      |
| 56 / 109     |     | Arduino® UNO Q |          | Modified: 26/06/2026 |

Arduino® UNO Q
| 引脚 名称              | MCU/SoC 引脚 | 域名       | 注释                  |     |
| ------------------ | ---------- | -------- | ------------------- | --- |
| 37 SOC_GPIO_0_SE0  | -          | 1.8V MPU | SoC GPIO 0 (SE0)    |     |
|                    |            | 模拟       | ⽿机R                 |     |
| 38 HPH_R           | -          |          |                     |     |
| 39 SOC_GPIO_1_SE0  | -          | 1.8V MPU | SoC GPIO 1 (SE0)    |     |
|                    |            | 模拟       | ⽿机REF               |     |
| 40 HPH_REF         | -          |          |                     |     |
| 41 SOC_GPIO_2_SE0  | -          | 1.8V MPU | SoC GPIO 2 (SE0)    |     |
|                    |            | 模拟       | ⽿机检测                |     |
| 42 HS_DET          | -          |          |                     |     |
| 43 SOC_GPIO_3_SE0  | -          | 1.8V MPU | SoC GPIO 3 (SE0)    |     |
| 44 GND             | -          | 电源       | 接地                  |     |
| 45 SOC_GPIO_86_SE0 | -          | 1.8V MPU | SoC GPIO 86 (SE0)   |     |
| 46 SOC_GPIO_98     | -          | 1.8V MPU | SoC GPIO 98         |     |
| 47 SOC_GPIO_82_SE0 | -          | 1.8V MPU | SoC GPIO 82 (SE0)   |     |
| 48 SOC_GPIO_99     | -          | 1.8V MPU | SoC GPIO 99         |     |
| 49 SOC_GPIO_18     | -          | 1.8V MPU | SoC GPIO 18         |     |
| 50 SOC_GPIO_100    | -          | 1.8V MPU | SoC GPIO 100        |     |
| 51 SOC_GPIO_28     | -          | 1.8V MPU | SoC GPIO 28         |     |
| 52 SOC_GPIO_101    | -          | 1.8V MPU | SoC GPIO 101        |     |
| 53 +3V3 (输出)       | -          | 电源       | 3.3V电源输出            |     |
| 54 +5V_USB (输出)    | -          | 电源       | 5 V 电源输出            |     |
| +3V3 (输出)          |            | 电源       | 3.3V电源输出            |     |
| 55                 | -          |          |                     |     |
| +5V_USB (输出)       |            | 电源       | 5 V 电源输出            |     |
| 56                 | -          |          |                     |     |
|                    |            | 电源       | 1.8 V 电源轨           |     |
| 57 +1V8 (IN)       | -          |          |                     |     |
|                    |            | 电源       | 接地                  |     |
| 58 GND             | -          |          |                     |     |
| 59 VCOIN (IN)      | -          | 电源       | 系统电压（PMIC RTC）      |     |
| 60 VBAT (OUT)      | -          | 电源       | 系统电压（保留⽤于系统设计和未来功能） |     |
注：JMISC上的SoC GPIO引脚为专⽤接⼝ (⾮创客GPIO)。MCU采⽤3.3V逻辑电平，MPU采⽤1.8V逻辑电平，⾳频/
⻨克⻛为模拟信号。
| 57 / 109 |     | Arduino® UNO Q |     | Modified: 26/06/2026 |
| -------- | --- | -------------- | --- | -------------------- |

Arduino® UNO Q
22.2 JMEDIA (B2) (JMEDIA1) - 引脚功能概述
引脚 名称 域名 注释
1 GND 电源 接地
2 GND 电源 接地
3 MIPI_DSI0_CLK_M MIPI D-PHY DSI 时钟 −
4 MIPI_DSI0_L1_P MIPI D-PHY DSI 通道1 +
5 MIPI_DSI0_CLK_P MIPI D-PHY DSI 时钟 +
6 MIPI_DSI0_L1_M MIPI D-PHY DSI 通道1 −
7 GND 电源 接地
8 GND 电源 接地
9 MIPI_DSI0_L2_M MIPI D-PHY DSI lane2 −
10 MIPI_DSI0_L0_P MIPI D-PHY DSI lane0 +
11 MIPI_DSI0_L2_P MIPI D-PHY DSI lane2 +
12 MIPI_DSI0_L0_M MIPI D-PHY DSI lane0 −
13 GND 电源 接地
14 GND 电源 接地
15 MIPI_DSI0_L3_M MIPI D-PHY DSI lane3 −
16 SOC_CAM_MCLK0 (GPIO_20) 1.8V MPU 摄像机主时钟 0
17 MIPI_DSI0_L3_P MIPI D-PHY DSI lane3 +
18 SOC_CAM_MCLK1 (GPIO_21) 1.8V MPU 摄像机主时钟 1
19 GND 电源 接地
20 GND 电源 接地
21 CSI0_C0_LN0_M MIPI D-PHY CSI0 data0 −
22 CCI_I2C_SDA1 (GPIO_29) 1.8V MPU 相机控制 I2C SDA1
23 CSI0_B0_LN0_P MIPI D-PHY CSI0 data0 +
24 CCI_I2C_SCL1 (GPIO_30) 1.8V MPU 相机控制 I2C SCL1
25 GND 电源 接地
26 GND 电源 接地
27 CSI0_B1_LN1_M MIPI D-PHY CSI0 data1 −
28 CSI1_B2_LN3_P MIPI D-PHY CSI1 data3 +
29 CSI0_A1_LN1_P MIPI D-PHY CSI0 data1 +
30 CSI1_C2_LN3_M MIPI D-PHY CSI1 data3 −
31 GND 电源 接地
32 GND 电源 接地
33 CSI0_A0_CLK_M MIPI D-PHY CSI0 时钟 −
34 CSI1_C1_LN2_P MIPI D-PHY CSI1 data2 +
35 CSI0_NC_CLK_P MIPI D-PHY CSI0 时钟 +
36 CSI1_A2_LN2_M MIPI D-PHY CSI1 data2 −
37 GND 电源 接地
38 GND 电源 接地
39 CSI0_A2_LN2_M MIPI D-PHY CSI0 data2 −
58 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
| 引脚  | 名称  | 域名  | 注释  |     |
| --- | --- | --- | --- | --- |
CSI1 时钟 +
40 CSI1_NC_CLK_P MIPI D-PHY
|     | 41 CSI0_C1_LN2_P | MIPI D-PHY | CSI0 data2 + |     |
| --- | ---------------- | ---------- | ------------ | --- |
CSI1 时钟 −
42 CSI1_A0_CLK_M MIPI D-PHY
电源 接地
43 GND
|     | 44 GND           | 电源         | 接地           |     |
| --- | ---------------- | ---------- | ------------ | --- |
|     | 45 CSI0_C2_LN3_M | MIPI D-PHY | CSI0 data3 − |     |
|     | 46 CSI1_A1_LN1_P | MIPI D-PHY | CSI1 data1 + |     |
|     | 47 CSI0_B2_LN3_P | MIPI D-PHY | CSI0 data3 + |     |
|     | 48 CSI1_B1_LN1_M | MIPI D-PHY | CSI1 data1 − |     |
|     | 49 GND           | 电源         | 接地           |     |
|     | 50 GND           | 电源         | 接地           |     |
相机控制 I2C SCL0
51 CCI_I2C_SCL0 (GPIO_23) 1.8V MPU
|     | 52 CSI1_B0_LN0_P | MIPI D-PHY | CSI1 data0 + |     |
| --- | ---------------- | ---------- | ------------ | --- |
相机控制 I2C SDA0
53 CCI_I2C_SDA0 (GPIO_22) 1.8V MPU
|     | 54 CSI1_C0_LN0_M | MIPI D-PHY | CSI1 data0 − |     |
| --- | ---------------- | ---------- | ------------ | --- |
电源 接地
55 GND
电源 接地
56 GND
|     | 57 VIN (IN)  | 电源  | 7-24 V 输⼊ |     |
| --- | ------------ | --- | --------- | --- |
|     | 58 +3V3 (输出) | 电源  | 3.3V电源输出  |     |
|     | 59 VIN (IN)  | 电源  | 7-24 V 输⼊ |     |
|     | +3V3 (输出)    | 电源  | 3.3V电源输出  |     |
60
注：MIPI CSI/DSI通道为D-PHY差分对，⽽⾮通⽤I/O。控制线（CCI_I2C_*、SOC_CAM_MCLK*）属于1.8V MPU
域。JMEDIA接⼝上的VIN为原始7-24V输⼊（仅供电）。
| 59 / 109 |     | Arduino® UNO Q |     | Modified: 26/06/2026 |
| -------- | --- | -------------- | --- | -------------------- |

Arduino® UNO Q
22.3 Qwiic (A4) (QWIIC1) - 引脚功能概述
|     | 引脚 名称      | ⽹络 / 功能         |     | 域名    | 注释         |     |
| --- | ---------- | --------------- | --- | ----- | ---------- | --- |
|     | 1 GND      | 接地              |     | 电源    | -          |     |
|     | 2 +3V3 OUT | PWR_3P3V        |     | 电源    | Qwiic设备的供货 |     |
|     | 3 SDA      | PD13 (I2C4_SDA) |     | 3.3 V | -          |     |
|     | 4 SCL      | PD12 (I2C4_SCL) |     | 3.3 V | -          |     |
22.4 JSPI (A5) (JSPI1) - 引脚功能概述
|     | 引脚 名称   | ⽹络 / 功能         |     | 域名    | 注释   |     |
| --- | ------- | --------------- | --- | ----- | ---- | --- |
|     | 1 MISO  | PC2 (SPI2_MISO) |     | 3.3 V | -    |     |
|     |         |                 |     | 电源    | 仅供电⼒ |     |
|     | 2 +5V   | 5V_USB_VBUS     |     |       |      |     |
|     | 3 SCK   | PD1 (SPI2_SCK)  |     | 3.3 V | -    |     |
|     | 4 MOSI  | PC3 (SPI2_MOSI) |     | 3.3 V | -    |     |
|     | 5 RESET | MCU_NRST        |     | 3.3 V | -    |     |
|     |         | 接地              |     | 电源    |      |     |
|     | 6 GND   |                 |     |       | -    |     |
22.5 JCTL (A1) (JCTL1) - 引脚功能概述
|     | 引脚 名称        | ⽹络 / 功能           |     |     | 域名 注释       |     |
| --- | ------------ | ----------------- | --- | --- | ----------- | --- |
|     |              | 接地                |     |     | 电源          |     |
|     | 1 GND        |                   |     |     | -           |     |
|     | 2 USB_BOOT   | ⾃举电路              |     |     | 1.8 V -     |     |
|     | 3 VOL_DOWN   | GPIO_36           |     |     | 1.8 V GPIO  |     |
|     | 4 SOC_SE4_TX | UART TX (SE4) 控制台 |     |     | 1.8 V 系统控制台 |     |
|     | 5 VOL_UP     | GPIO_96           |     |     | 1.8 V GPIO  |     |
|     | 6 SOC_SE4_RX | UART RX (SE4) 控制台 |     |     | 1.8 V 系统控制台 |     |
|     | 7 GND        | 接地                |     |     | 电源 -        |     |
PM4125 复位
|          | 8 PMIC_RESET    |                |                |     | 1.8 V -       |                      |
| -------- | --------------- | -------------- | -------------- | --- | ------------- | -------------------- |
|          |                 |                |                |     | 电源 1.8 V 参考资料 |                      |
|          | 9 +1V8 OUT      | VREG_L15A_1P8V |                |     |               |                      |
|          |                 | VBUS电源开关禁⽤     |                |     | 控制VBUS路径      |                      |
|          | 10 VBUS_DISABLE |                |                |     | 1.8 V         |                      |
| 60 / 109 |                 |                | Arduino® UNO Q |     |               | Modified: 26/06/2026 |

Arduino® UNO Q
22.6 JDIGITAL (A2) (JDIGITAL1) - 引脚功能概述
| 引脚 名称 | MCU 引脚 | 功能  |     | 域名 注释 |     |
| ----- | ------ | --- | --- | ----- | --- |
- USART1_RX
| 1 D0 | PB7 |     |     | 3.3 V UART |     |
| ---- | --- | --- | --- | ---------- | --- |
- TIM4_CH2
- USART1_TX
| 2 D1 | PB6 |     |     | 3.3 V UART |     |
| ---- | --- | --- | --- | ---------- | --- |
- TIM4_CH1
| 3 D2 | PB3 | - TIM2_CH2 |     | 3.3 V - |     |
| ---- | --- | ---------- | --- | ------- | --- |
- OPAMP2_OUTPUT
PWM / / 不⽀持 5 V 电压
| 4 ~D3 | PB0 |     |     | 3.3 V |     |
| ----- | --- | --- | --- | ----- | --- |
- TIM3_CH3
- FDCAN1_TX
| 5 D4 | PA12 |     |     | 3.3 V - |     |
| ---- | ---- | --- | --- | ------- | --- |
- TIM1_ETR
- FDCAN1_RX
| 6 ~D5 | PA11 |     |     | 3.3 V PWM |     |
| ----- | ---- | --- | --- | --------- | --- |
- TIM1_CH4
| 7 ~D6  | PB1 | - TIM3_CH4  |     | 3.3 V PWM |     |
| ------ | --- | ----------- | --- | --------- | --- |
| 8 D7   | PB2 | - TIM8_CH4N |     | 3.3 V -   |     |
| 9 D8   | PB4 | - TIM3_CH1  |     | 3.3 V -   |     |
| 10 ~D9 | PB8 | - TIM4_CH3  |     | 3.3 V PWM |     |
- SPI2_SS (芯⽚选择)
| 11 ~D10 | PB9 |     |     | 3.3 V PWM |     |
| ------- | --- | --- | --- | --------- | --- |
- TIM4_CH4
- SPI2_MOSI
| 12 ~D11 | PB15 |     |     | 3.3 V PWM |     |
| ------- | ---- | --- | --- | --------- | --- |
- TIM1_CH3N
- SPI2_MISO
| 13 D12 | PB14 |     |     | 3.3 V - |     |
| ------ | ---- | --- | --- | ------- | --- |
- TIM1_CH2N
- SPI2_SCK
| 14 D13 | PB13 |     |     | 3.3 V - |     |
| ------ | ---- | --- | --- | ------- | --- |
- TIM1_CH1N
| 15 GND  | -   | - 接地   |     | 电源 -              |     |
| ------- | --- | ------ | --- | ----------------- | --- |
| 16 AREF | -   | - 模拟参考 |     | - 模拟基准引脚（⾮GPIO引脚） |     |
- I2C2_SDA
| 17 D20 | PB11 |     |     | 3.3 V - |     |
| ------ | ---- | --- | --- | ------- | --- |
- TIM2_CH4
- I2C2_SCL
| 18 D21 | PB10 |     |     | 3.3 V - |     |
| ------ | ---- | --- | --- | ------- | --- |
- TIM2_CH3
所有 JDIGITAL 线路均采⽤ 3.3 V 逻辑电平。⼤多数引脚采⽤ FT 型 I/O 结构，作为输⼊时可耐受 5 V 电压。D3
| 61 / 109 |     |     | Arduino® UNO Q |     | Modified: 26/06/2026 |
| -------- | --- | --- | -------------- | --- | -------------------- |

Arduino® UNO Q
（PB0）采⽤ TT 型 I/O 结构，仅可耐受 3.6 V 电压，在任何模式下均不得向该引脚施加 5 V 电压。
22.7 JANALOG (A3) (JANALOG1) - 引脚功能概述
| 引脚 名称   | ⽹络 / MCU 引脚 | 功能                   | 域名    | 注释         |
| ------- | ----------- | -------------------- | ----- | ---------- |
| 1 BOOT  | MCU_BOOT0   | - ⾃举电路               | 3.3 V | -          |
| 2 IOREF | PWR_3P3V    | - I/O电压基准（镜像3.3V电源轨） | 电源    | 仅输出；禁⽌反向馈⼊ |
- MCU 复位
| 3 RESET        | MCU_NRST    |             | 3.3 V | -    |
| -------------- | ----------- | ----------- | ----- | ---- |
|                |             | - 3.3 V 电源  | 电源    |      |
| 4 +3V3 OUT     | PWR_3P3V    |             |       | -    |
|                |             | - 5V电源（直通）  | 电源    | 仅供电⼒ |
| 5 +5V USB VBUS | 5V_USB_VBUS |             |       |      |
|                |             | - 接地        | 电源    |      |
| 6 GND          | GND         |             |       | -    |
| 7 GND          | GND         | - 接地        | 电源    | -    |
| 8 VIN IN       | DC_IN       | - 7-24 V 输⼊ | 电源    | 仅供电⼒ |
- ADC 输⼊
|            |     |        | 模拟 / 3.3 V | 直接ADC / 不耐5V |
| ---------- | --- | ------ | ---------- | ------------ |
| 9 A0 / D14 | PA4 | - DAC0 |            |              |
- TIM2_CH1
- ADC 输⼊
|             |     |        | 模拟 / 3.3 V | 直接ADC / 不耐5V |
| ----------- | --- | ------ | ---------- | ------------ |
| 10 A1 / D15 | PA5 | - DAC1 |            |              |
- TIM3_CH1
- ADC 输⼊
| 11 A2 / D16 | PA6 | - OPAMP2_INPUT+ | 模拟 / 3.3 V |     |
| ----------- | --- | --------------- | ---------- | --- |
- TIM3_CH2
- ADC 输⼊
| 12 A3 / D17 | PA7 |     | 模拟 / 3.3 V | -   |
| ----------- | --- | --- | ---------- | --- |
- OPAMP2_INPUT−
- ADC 输⼊
模拟 / 3.3 V
| 13 A4 / D18 | PC1 | - I2C3_SDA |     | -   |
| ----------- | --- | ---------- | --- | --- |
- LPTIM1_CH1
- ADC 输⼊
| 14 A5 / D19 | PC0 | - I2C3_SCL | 模拟 / 3.3 V | -   |
| ----------- | --- | ---------- | ---------- | --- |
- LPTIM1_IN1
A0（PA4）和A1（PA5）是直接参考VREF+的STM32U585 ADC输⼊引脚。它们不耐受5V电压，有效输⼊范围为0-
VREF+（≈3.3V）。引脚绝对最⼤电压为VDD + 0.3 V（约3.6 V）。超过此电压时，MCU内部保护⼆极管将开始导
| 62 / 109 |     | Arduino® UNO Q |     | Modified: 26/06/2026 |
| -------- | --- | -------------- | --- | -------------------- |

Arduino® UNO Q
通。该接⼝还提供5V_SYS和PWR_3P3V电源引脚，仅⽤于电源供应。切勿向A0或A1引脚施加5V电压。IOREF引脚
连接⾄3.3V电源轨（PWR_3P3V），作为扩展板的参考/输出端⼝，严禁将其⽤于向主板回馈电源。
⾼速外围设备
23
USB-C: ⽀持⻆⾊切换功能的USB 3.1接⼝。通过ANX7625 DSI转DP桥接器实现DisplayPort替代模式。该连接器的超⾼
速差分线对同时服务于DP替代模式和USB 3.1数据传输。当DisplayPort替代模式激活时，USB数据传输速率将降低。
摄像头: 四通道MIPI-CSI-2（1.8V I/O）。
显⽰: 四通道MIPI-DSI接⼝接⼊ANX7625芯⽚，实现USB-C端⼝的DisplayPort替代模式。
⽆线: 双频Wi-Fi®（802.11a/b/g/n/ac）与Bluetooth®5.1集成于共享模块。
63 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
电路板操作
24
24.1 ⼊⻔指南 - Arduino App Lab
Arduino App Lab [1] 是⼀个统⼀编辑器，可在开发板的两个处理器上构建并运⾏项⽬。项⽬即为App，可包含：
在Linux系统（Qualcomm Dragonwing™ QRB2210）上运⾏的Python®程序
在微控制器（MCU）（STM32U585）上运⾏的Arduino程序
可选的Bricks（预打包服务，如AI模型、Web服务器或API客⼾端）与应⽤程序并⾏部署（同样在Linux系统上运⾏）。
App通过Bridge在Linux侧与微控制器之间交换数据。
Arduino App Lab 可安装在您的电脑上，或直接在单板计算机模式的 UNO Q 上运⾏。此配置推荐使⽤ UNO Q 的 4GB
LPDDR4X 版本，以确保有⾜够内存⽀持稳定运⾏和资源密集型应⽤。使⽤该开发板的⽅法：
在Arduino App Lab中启动现成⽰例，根据需求进⾏定制，或使⽤集成编辑器从零构建新应⽤。
点击Arduino App Lab中的Run按钮[1]。
编辑器将构建Linux组件、烧录MCU程序、部署所选Bricks，并启动板载所有组件。
编辑器中可同时查看双⽅⽇志，⽆需离开Arduino App Lab即可进⾏迭代开发。
⾸次设置时：
1. 安装Arduino App Lab [1]并启动，连接UNO Q开发板：采⽤USB-C数据线进⼊PC主机模式，或直接供电进⼊单板
计算机模式。
2. 该开发板将⾃动检查更新。若有可⽤更新，系统将提⽰您安装。更新完成后，需重新启动Arduino App Lab[1]。
3. 初始设置将要求您为设备设置名称和密码，同时需提供本地⽹络的Wi-Fi®凭证。
4. 测试开发板时，请在Arduino App Lab[1]的“Examples”(⽰例) 部分选择⼀个⽰例应⽤程序，点击右上⻆的“运⾏”按
钮。您也可在“App”板块创建新应⽤。
5. App的状态可在App控制台选项卡中监控。
注意:在PC-hosted模式下，⾸次设置需要USB数据连接。之后可通过局域⽹（SSH）使⽤⽹络⽬标。在单板计算机
(SBC)模式下，设置⽆需USB数据连接，只需为板卡供电，待其加⼊⽹络后即可使⽤⽹络⽬标。SBC模式下外设（键
盘、⿏标、USB摄像头、⻨克⻛）需使⽤具备外接电源传输功能的USB-C转接头。当DisplayPort替代模式激活时，
USB数据传输速率将降低。.
使⽤5V/3A的USB-C电源适配器及数据线供电，或参照输⼊电源部分说明通过5V或VIN引脚供电（USB-C仅⽀持5V / VIN⽀
持7-24V）。
⾸次启动通常需20-30秒完成Linux系统初始化。请等待启动LED序列或LED矩阵动画结束再与开发板交互。
64 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
24.2 Bricks
在Arduino应⽤实验室中，Bricks是模块化构建块，可让您⽆需编写底层基础设施即可扩展应⽤程序。每个Brick封装了现
成的功能，例如传感器集成、AI模型、数据库或⽤⼾界⾯，您可将其直接拖⼊项⽬中使⽤。典型Bricks提供：
⼀个AI模型 (例如物体分类或关键词检测)
⼀个Web UI或REST API服务
与外部数据源的集成
Bricks与App并⾏部署，并由Linux侧管理。典型⼯作流如下：
1. 在Arduino App Lab中创建应⽤程序。
2. 选择应⽤程序应使⽤的任意Brick。
3. 添加您的Python®代码（Linux）和/或Arduino草图（MCU）。
4. 需将Brick导⼊`main.py`⽂件，并按Brick的API进⾏初始化。
5. 点击“Run”部署Linux应⽤程序，烧录MCU，并启动应⽤程序及其Bricks组件。
6. Bridge⼯具负责处理Linux与MCU之间的数据交换。
当应⽤程序处于绑定运⾏状态时，USB接⼝可能被系统占⽤。请使⽤Arduino App Lab [1]进⾏部署和监控。若需通
过USB使⽤外部命令⾏⼯具，请停⽌应⽤程序或断开开发板连接。
24.3 Hello World
让我们⽤经典的Arduino“Hello World”——闪烁LED⽰例来编程UNO Q。这有助于验证该板是否已正确连接⾄Arduino App
Lab。
1. 打开Arduino App实验室。它从“Examples”部分开始。
2. 若未使⽤单板计算机模式，请将UNO Q连接⾄电脑。
3. 打开“Blink LED”⽰例。阅读⽰例说明以了解App⼯作原理。
4. 点击“Run”并等待上传完成。
此时您应能看到内置RGB LED的红⾊通道以⼀秒亮起、⼀秒熄灭的节奏循环闪烁。该LED通过Arduino程序由STM32U585
微控制器驱动。
您可以从空⽩ App 开始，或使⽤现有⽰例。⾸次使⽤时，建议通过“Hello World”⽰例学习基本结构。
每次运⾏App时，微控制器程序都会被编译，同时Python®应⽤程序会在Linux系统上启动。根据复杂程度，此过程
可能需要⻓达⼀分钟。
65 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
24.4 如何检查应⽤程序是否正在运⾏
在 App Lab 中打开控制台。共有三个选项卡：
启动：启动序列⽇志，包括MCU编译和Linux部署
主程序 (Python®): Python®应⽤程序输出 (print())
Sketch (微控制器)：Arduino程序串⾏输出 (Serial.println())
应⽤程序可能启动成功，但仍存在运⾏时问题。请检查Python®⽇志中的错误信息。若发⽣草图编译错误，启动过程将被
中⽌。
66 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
24.5 电源按钮
UNO Q 包含⼀个电源按钮（JBTN1），可⽤于重启开发板。
UNO Q Power Button
⻓按 (≥5秒):重启Linux系统（MPU）。此操作不会切断电路板电源。
注: ⻓按重启按钮将重启Linux环境，可能中断正在运⾏的应⽤程序。请保存⼯作内容，并在适⽤情况下确保外部进
程安全关闭。供电后主板将⾃动启动，正常启动时⽆需按压按钮。
24.6 在线资源
在Project Hub[3]探索社区项⽬，浏览Library Reference[4]了解⽀持的API，并在Arduino Store [5]选购配件，例如Qwiic
传感器、UNO扩展板和载体板。
67 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
机械层信息
25
电路板尺⼨为68.58毫⽶×53.34毫⽶，底部元件⾼度控制在2毫⽶以下，以便堆叠⾄载体基座上。其轮廓与孔位布局遵循
UNO规格，兼容该标准。
|     | 3 mm | 8.5 mm |     |     |     |
| --- | ---- | ------ | --- | --- | --- |
1 mm
2x 3.01 mm
|     | 10.18 mm | 8.53 mm |     |     |     |
| --- | -------- | ------- | --- | --- | --- |
68.58 mm
|     | 15.24 mm           | 2x 2.54 mm |      |     |     |
| --- | ------------------ | ---------- | ---- | --- | --- |
|     | 2.05 mm 2x 1.02 mm |            | 5 mm |     |     |
0.73 mm
6.4 mm
17.78 mm
3.88 mm
|     |     | 4x R1.6 mm |     |     | 53.34 mm |
| --- | --- | ---------- | --- | --- | -------- |
38.5 mm
2x 2.5 mm
7.62 mm
2x 2.54 mm
2x 3.6 mm x 45°
|     | 13.97 mm |     | 7.43 mm | 2x 1.3 mm |     |
| --- | -------- | --- | ------- | --------- | --- |
12.45 mm
| 68 / 109 |     | Arduino® UNO Q |     |     | Modified: 26/06/2026 |
| -------- | --- | -------------- | --- | --- | -------------------- |

Arduino® UNO Q
26 Português
Descrição
O Arduino® UNO Q (doravante denominado UNO Q) é um computador de placa única que combina o
microprocessador Qualcomm® Dragonwing™ QRB2210 (MPU), um Arm® Cortex®-A53 quad-core com sistema
operativo Debian Linux, com o microcontrolador STMicroelectronics STM32U585 (MCU), um Arm® Cortex®-M33
com Arduino Core no sistema operativo Zephyr. O sistema Linux e o microcontrolador comunicam-se através da
Bridge, a biblioteca RPC (Remote Procedure Call) da Arduino. Isso permite que os Arduino sketch no
microcontrolador acessem os serviços Linux para tarefas de alto nível, enquanto as aplicações Linux podem
interagir com os periféricos do microcontrolador para lidar com operações em tempo real dentro do mesmo
projeto.
O UNO Q vem com armazenamento eMMC incorporado (opções de 16 GB, 32 GB) e LPDDR4X SDRAM (opções de 2
GB, 4 GB) para executar o Linux e os seus projetos com facilidade. Possui Wi-Fi® 5 de banda dupla e Bluetooth® 5.1
para conectividade sem fios, um conector USB-C® com entrada de alimentação e saída de vídeo e conectores
compatíveis com Arduino para fácil expansão com shields, carriers e acessórios.
O UNO Q integra-se perfeitamente com o Arduino App Lab, permitindo que os programadores combinem Arduino
sketch, aplicações Linux e modelos de IA num único ambiente. O App Lab pode ser executado diretamente na placa
ou a partir de um PC conectado, oferecendo exemplos prontos a utilizar e a flexibilidade para criar aplicações
personalizadas adaptadas aos seus projetos.
69 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
Áreas
Prototipagem, IA e ML de ponta, visão artificial, educação, dispositivos inteligentes, robótica, automação residencial
e predial, jogos
| 70 / 109 | Arduino® UNO Q | Modified: 26/06/2026 |
| -------- | -------------- | -------------------- |

Arduino® UNO Q
ÍNDICE
27 Exemplos De Aplicações
O UNO Q combina um processador Linux com capacidade para IA com um microcontrolador em tempo real,
oferecendo o melhor da computação de alto nível e do controlo determinístico. Além dessa arquitetura dupla, ele
suporta um amplo ecossistema de shields Arduino, carriers, nós Modulino® e acessórios de terceiros, tornando-o
uma plataforma flexível para diversas aplicações.
Prototipagem: provas de conceito rápidas, como ferramentas de inspeção baseadas em visão, quiosques
inteligentes ou computadores compactos de ponta com conectividade integrada.
Educação: Ensino de Linux, programação em tempo real, IA e visão computacional por meio de aprendizagem
baseada em projetos, desde experiências científicas até robôs educacionais interativos.
Robótica: Robôs de entrega autônomos, companheiros que seguem gestos e braços robóticos com feedback
visual, combinando visão Linux com controle de motor acionado por MCU.
Dispositivos de consumo inteligentes: Câmaras inteligentes DIY, ecrãs interativos ou projetos de RA
alimentados por câmaras duplas e aceleração GPU.
Automação residencial e predial: Campainhas inteligentes com reconhecimento facial, sistemas controlados
por voz e hubs climáticos personalizados.
Jogos: emulação de consolas retrô, gabinetes de arcade personalizados ou jogabilidade aprimorada com
controles baseados em gestos, rastreamento facial e feedback em tempo real.
71 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
28 Características
28.1 UNO Q Variantes
O UNO Q está disponível em duas variantes:
ABX00162: 2 GB de RAM, 16 GB de armazenamento integrado
ABX00173: 4 GB de RAM, 32 GB de armazenamento integrado
28.2 Especificações Gerais
28.2.1 Processamento & Memória
Subsistema Detalhes
- Qualcomm Dragonwing™ QRB2210 - Sistema em chip (SoC) (MPU) (SOC1): 4 × Arm Cortex-
A53 a 2,0 GHz, 64 bits
- GPU Adreno 702 a 845 MHz (gráficos 3D)
MPU principal - ISPs duplos: 13 MP + 13 MP ou 25 MP a 30 fps
- Sistema operativo Debian (suporte upstream)
- E/S: USB 3.1 com capacidades de troca de funções através do conector USB, SDIO 3.0, MIPI-
CSI-2 de 4 vias e MIPI-DSI de 4 vias
MCU em tempo - ST STM32U585 (MCU) (MCU1), Arm Cortex-M33 até 160 MHz
real
- Arduino Core no sistema operativo Zephyr
72 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
Subsistema Detalhes
- 2 MB de memória Flash, 786 kB de SRAM
- Opções eMMC de 16 ou 32 GB (EMMC1) para SO/dados
Memória do
sistema
- Opções LPDDR4X de 2 GB ou 4 GB (single-rank, 32 bits) (DRAM1)
O Qualcomm Dragonwing™ QRB2210 I/O opera a 1,8 V. O MPU controla as interfaces da câmara MIPI-CSI-2 e do
ecrã MIPI-DSI no JMEDIA, bem como os pontos finais GPIO e áudio do MPU (SoC) de 1,8 V expostos no JMISC. O
JMISC é um conector de tensão mista que também transporta sinais MCU de 3,3 V e áudio analógico juntamente
com as linhas MPU de 1,8 V. O vídeo DisplayPort é fornecido pelo ANX7625 integrado, que converte o MIPI-DSI do
MPU para DisplayPort Alt-Mode no USB-C. O STM32U585 gerencia ADC, PWM, CAN, a matriz LED e os conectores de
3,3 V (JDIGITAL, JANALOG, JSPI e Qwiic).
28.2.2 Conectividade & Mídia
Subsistema Detalhes
- WCBN3536A (Qualcomm WCN3980) (U2901)
Módulo sem
fios
- Wi-Fi® 5 802.11a/b/g/n/ac (banda dupla) + Bluetooth® 5.1
Porta USB-C - USB 3.1 com capacidades de troca de funções
(JUSB1)
- Modo alternativo DisplayPort através da ponte ANX7625 DSI-para-DP (U3001) (os pares
diferenciais SuperSpeed no Tipo C são encaminhados para o modo alternativo DP)
- Saída de vídeo (modo SBC): suporta monitores Full HD (1920 × 1080p); a resolução ideal é
1280 × 720p
73 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
| Subsistema | Detalhes |     |     |
| ---------- | -------- | --- | --- |
- A negociação USB Power Delivery solicita apenas um contrato de 5 V / 3 A (sem perfis de
tensão mais elevada)
- Proteção VBUS load-switch/back-drive (Q2801)
O módulo sem fios utiliza SDIO para dados Wi-Fi® e um UART para controlo Bluetooth®, com uma antena PCB
partilhada.
28.2.3 Expansão & Conectores
| Interface | Tensão & Número |     |     |
| --------- | --------------- | --- | --- |
Detalhes
| (Conector) | pin |     |     |
| ---------- | --- | --- | --- |
- Linhas de alta velocidade para câmera/monitor (MIPI DSI, CSI)
- Barramento de controle da câmera (CCI I²C) - dedicado, não GPIO de
uso geral
| JMEDIA    | Sinais de 1,8 V, 60 |     |     |
| --------- | ------------------- | --- | --- |
| (JMEDIA1) | pinos               |     |     |
- Relógios de câmara (SOC_CAM_MCLK0/1)
- Também transporta trilhos de alimentação (+3V3 OUT, VIN IN) e
GND
| JMISC (JMISC1) | Misto 1,8 V / 3,3 V, 60 | - GPIO e SDIO mistos |     |
| -------------- | ----------------------- | -------------------- | --- |
pinos
- Periféricos MCU: SDMMC1, TRACE, PSSI (câmara paralela), I²C4,
pinos MCO/CRS_SYNC, OPAMP1
- Terminais de áudio: Mic2 INP/INM/BIAS, Auscultadores L/R + REF,
LineOut P/M, Auricular P/R, HS_DET
| 74 / 109 |     | Arduino® UNO Q | Modified: 26/06/2026 |
| -------- | --- | -------------- | -------------------- |

Arduino® UNO Q
| Interface | Tensão & Número |     |     |
| --------- | --------------- | --- | --- |
Detalhes
| (Conector) | pin |     |     |
| ---------- | --- | --- | --- |
- Bancos GPIO MPU (SoC) (SE0) a 1,8 V
- Também transporta trilhos de alimentação (+5V USB OUT, +3V3
OUT, +1V8 OUT, VBAT OUT, VCOIN IN) e GND
- Consola SE4 UART
- Entrada de arranque USB forçada
| JCTL (JCTL1) | 1,8 V, 10 pinos | - Entrada de reinicialização PMIC |     |
| ------------ | --------------- | --------------------------------- | --- |
- Desativação do interruptor de alimentação VBUS
- Trilho de 1,8 V e GND
JDIGITAL
|     | 3,3 V, 18 pinos | - E/S digital para SPI, I²C, UART, PWM, CAN |     |
| --- | --------------- | ------------------------------------------- | --- |
(JDIGITAL1)
JANALOG
|     | 3,3 V, 14 pinos | - E/S analógica - Canais ADC e referências |     |
| --- | --------------- | ------------------------------------------ | --- |
(JANALOG1)
- SPI dedicado: MOSI, MISO, SCLK
- Reinicialização do MCU (NRST)
Lógica de 3,3 V, 6
JSPI (JSPI1)
pinos + 5 V VBUS
- Terra
- 5 V VBUS (alimentação USB)
| Qwiic (QWIIC1) | 3,3 V, 4 pinos | - I²C (ecossistema Qwiic) |     |
| -------------- | -------------- | ------------------------- | --- |
28.3 Produtos Relacionados
Shields Arduino UNO via JDIGITAL e JANALOG
Placas carrier compatíveis com UNO Q
Cabo USB-C completo de 24 pin
Dongle USB-C com capacidade de fornecimento de energia externa
| 75 / 109 |     | Arduino® UNO Q | Modified: 26/06/2026 |
| -------- | --- | -------------- | -------------------- |

Arduino® UNO Q
29 Classificações
29.1 Potência De Entrada
Métodos de entrada UNO Q
| Fonte       | Intervalo de Tensão |        | Corrente Máxima | Conector                |     |
| ----------- | ------------------- | ------ | --------------- | ----------------------- | --- |
| USB-C VBUS  |                     | 5 V    | até 3 A         | Conector USB-C          |     |
| VIN (DC IN) |                     | 7-24 V |                 | - JMEDIA, JANALOG (VIN) |     |
| Pino 5 V    |                     | 5 V    | até 3 A         | JANALOG                 |     |
O UNO Q suporta duas entradas de alimentação: uma porta USB-C e uma entrada de 7-24 V CC. Através da USB
Power Delivery, solicita apenas o contrato de 5 V / 3 A e não solicita perfis PD de tensão mais elevada. Utilize uma
fonte e um cabo com classificação para 5 V a 3 A para evitar subtensão durante picos de atividade curtos, como
rajadas sem fios ou inicialização do ecrã. Uma fonte externa regulada de 5 V DC também pode ser utilizada para
fornecer energia à placa através do pino de 5 V no conector JANALOG.
O USB-C VBUS e a saída de 5 V do buck de 7-24 V são combinados por diodo OR no barramento de 5 V do sistema
(5V_SYS). A partir de 5V_SYS, o projeto deriva o nó pré-regulador de 3,8 V e, subsequentemente, o de 3,3 V. O
PMIC, alimentado por 5V_SYS, deriva o trilho de 1,8 V.
Proteção contra polaridade inversa: Verificado com -24 V aplicados à entrada DC IN. A operação é especificada
apenas com a polaridade correta. Não aplique tensão inversa durante o uso normal.
Caminho OR Schottky: A queda de tensão direta da saída buck para 5V_SYS foi medida da seguinte forma (injeção
JANALOG VIN, alimentação Rigol DP832 em série, medição Keithley DMM6500, carga ativa 8542B). A dissipação de
energia é calculada como P = I × Vf.
| 76 / 109 |     | Arduino® UNO Q |     |     | Modified: 26/06/2026 |
| -------- | --- | -------------- | --- | --- | -------------------- |

Arduino® UNO Q
|     | Corrente de carga |       | Queda direta (Vf) |        |     | Dissipação do díodo |        |
| --- | ----------------- | ----- | ----------------- | ------ | --- | ------------------- | ------ |
|     |                   | 1,0 A |                   | 0,35 V |     |                     | 0,35 W |
|     |                   | 1,5 A |                   | 0,37 V |     |                     | 0,56 W |
|     |                   | 2,0 A |                   | 0,39 V |     |                     | 0,78 W |
29.2 Condições Operacionais Recomendadas
Utilize os limites abaixo para dimensionar fontes de alimentação, definir tolerâncias de trilhos e planejar margem
térmica:
| Parâmetro |     |     | Símbolo | Mínimo | Típico | Máximo | Unidade |
| --------- | --- | --- | ------- | ------ | ------ | ------ | ------- |
VBUS_USBC
| Entrada USB-C |     |     |     | 4,5 | 5,0 | 5,5 | V   |
| ------------- | --- | --- | --- | --- | --- | --- | --- |
DC_IN
| Entrada CC |     |     |     | 7,0 | -   | 24,0 | V   |
| ---------- | --- | --- | --- | --- | --- | ---- | --- |
PWR_3P3V
| Trilho do sistema de 3,3 V |     |     |     | 3,1 | 3,3 | 3,5 | V   |
| -------------------------- | --- | --- | --- | --- | --- | --- | --- |
T_OP
| Temperatura de funcionamento |     |     |     | -10 | -   | 60  | °C  |
| ---------------------------- | --- | --- | --- | --- | --- | --- | --- |
Mínimo indica o valor contínuo mais baixo para operação regular; quedas breves podem causar reinicializações ou
quedas de ligação. Típico é o ponto nominal de projeto. Máximo não deve ser excedido. Para DC_IN (7-24 V),
selecione uma fonte que cubra confortavelmente a carga de 5 V e utilize cabos curtos para reduzir a queda de
tensão. A faixa PWR_3P3V reflete a tolerância do regulador e a carga. A faixa de temperatura refere-se ao ar
ambiente próximo à placa, e operar perto dos limites pode reduzir a corrente de saída disponível.
29.3 Tensão De Alimentação Integrada
| Tensão Rail |     | Origem / Regulador |     |     |     |     |     |
| ----------- | --- | ------------------ | --- | --- | --- | --- | --- |
Diodo OR de USB-C VBUS e saída buck de 7-24 V (ambos através de retificadores
| 5,0 V 5V_SYS |     |     |     |     |     |     |     |
| ------------ | --- | --- | --- | --- | --- | --- | --- |
Schottky)
| 3,8 V PWR_3P8V       |     | Redução (buck) de 5V_SYS   |                |     |     |     |                      |
| -------------------- | --- | -------------------------- | -------------- | --- | --- | --- | -------------------- |
| 3,3 V PWR_3P3V       |     | Redução (buck) de PWR_3P8V |                |     |     |     |                      |
| 1,8 V VREG_L15A_1P8V |     | PM4125 LDO L15A de 5V_SYS  |                |     |     |     |                      |
| 77 / 109             |     |                            | Arduino® UNO Q |     |     |     | Modified: 26/06/2026 |

Arduino® UNO Q
30 Funções Gerais
30.1 Pinout
| 78 / 109 | Arduino® UNO Q | Modified: 26/06/2026 |
| -------- | -------------- | -------------------- |

Arduino® UNO Q
30.2 Diagrama De Blocos
30.3 Fonte De Alimentação
O UNO Q suporta duas entradas de alimentação: uma porta USB-C e uma entrada de 7-24 V CC. O USB-C VBUS e a
saída de 5 V do buck de 7-24 V são combinados por diodo OR no barramento de 5 V do sistema (5V_SYS).
5V_SYS fornece o PM4125 PMIC (PMIC1) em USB_IN. O LDO L15A do PMIC fornece o trilho de 1,8 V
(VREG_L15A_1P8V) e alimenta os bancos de E/S do SoC, ANX7625 DVDD18, lógica digital Wi-Fi® e os shifters de
nível integrados. O trilho de 1,8 V também está disponível em JMISC. A partir de 5V_SYS, um buck gera o
PWR_3P8V (3,8 V) reservado para o design do sistema e recursos futuros. Um segundo regulador buck gera
PWR_3P3V para o STM32U585, o ANX7625 (trilhos de 3,3 V), o domínio Wi-Fi® de 3,3 V e os pinos do conector de 3,3
V.
Um MOSFET de canal P protegido (Q2801) pode fornecer USB VBUS a partir de 5V_SYS quando a placa funciona
como um host USB/OTG. O VCOIN alimenta apenas o relógio em tempo real do PMIC e não alimenta os domínios
Linux ou MCU.O VBAT liga-se ao PWR_3P8V e está reservado para o design do sistema e funcionalidades futuras.
79 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
Arduino UNO Q Power Tree
| 80 / 109 | Arduino® UNO Q | Modified: 26/06/2026 |
| -------- | -------------- | -------------------- |

Arduino® UNO Q
31 IU & Indicadores
LEDs RGB (controlados por Linux): Dois LEDs tricolores são acionados pelo processador de aplicativos
Qualcomm Dragonwing™ QRB2210 e expostos via /sys/class/leds/.
LED RGB 1 (D27301): canais: vermelho:usuário → GPIO_41, verde:usuário → GPIO_42,
azul:usuário → GPIO_60.
LED RGB 2 (D27302): canais: vermelho:pânico → GPIO_39, verde:wlan → GPIO_40, azul:bt →
GPIO_47.
Por predefinição, o LED RGB 2 indica o estado do sistema, PANIC, WLAN e BT, mas também pode ser
controlado pelo utilizador. A frequência PWM é de aproximadamente 2 kHz para transições de cor suaves.
LEDs RGB (controlados por MCU): Dois LEDs tricolores são acionados pelo STM32U585.
LED RGB 3 (D27401): LED3_R → PH10, LED3_G → PH11, LED3_B → PH12.
LED RGB 4 (D27402): LED4_R → PH13, LED4_G → PH14, LED4_B → PH15.
Os LEDs RGB são ativos baixos, o que significa que se acendem quando acionados para a lógica `0`.
Matriz LED (D27001..D27104): Matriz LED monocromática azul 8 × 13 (104 pixels) acionada pelo STM32U585.
Exibe o logótipo de inicialização por aproximadamente 20 a 30 segundos durante a inicialização do Linux. O
acesso à matriz antes da conclusão da inicialização pode interferir na operação do MCU.
81 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
LED de alimentação (D27201): Indicador verde ligado ao trilho de 3,3 V e aceso sempre que a placa é
alimentada.
32 MPU & MCU
Uma MPU (unidade de microprocessador) é um processador de aplicativos de alto desempenho projetado para
executar um sistema operacional completo e software complexos. Uma MCU (unidade de microcontrolador) é um
controlador pequeno e com baixo consumo de energia, focado em temporização rápida e precisa para E/S e
controle. O UNO Q combina ambos para emparelhar a computação ao nível do sistema operativo com um controlo
responsivo e crítico em termos de tempo numa placa única e comunicar através do Bridge, uma camada RPC
implementada em ambos os lados.
32.1 Processador De Aplicações (MPU)
O Qualcomm® Dragonwing™ QRB2210 é um Arm® Cortex®-A53 quad-core que executa o sistema operativo
Debian Linux. A sua E/S opera a 1,8 V e lida com mídia de alta velocidade e política Type-C/PD.
Domínio de tensão: 1,8 V para MPU (SoC) GPIO e interfaces de alta velocidade
Comanda JMEDIA: câmera MIPI-CSI-2 e pistas de exibição MIPI-DSI
Comanda 1,8 V MPU GPIO e terminais de áudio em JMISC (conector de tensão mista)
USB-C: troca de funções e negociação PD (solicita 5 V / 3 A)
Saída DisplayPort via ANX7625 integrado (converte MIPI-DSI para DP Alt-Mode)
32.2 Microcontrolador Em Tempo Real (MCU)
O STMicroelectronics® STM32U585 é um Arm® Cortex®-M33 que executa o Arduino Core no Zephyr OS. Ele
fornece temporização rápida e precisa para tarefas de controlo e conectores de E/S de 3,3 V.
Domínio de tensão: 3,3 V para GPIO e analógico (VREF+ ≈ 3,3 V)
Gerencia ADC, PWM, CAN, matriz LED, temporizadores
Lida com conectores de 3,3 V: JDIGITAL, JANALOG, JSPI, Qwiic
O JMISC lida com ambos os domínios: linhas MPU de 1,8 V ficam ao lado de sinais MCU de 3,3 V (por exemplo, PSSI,
SDMMC1, TRACE, I²C4) e analógico/áudio. Verifique os níveis de tensão ao conectar carrier ou lógica externa.
82 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
33 Comunicação Entre Processadores
O Qualcomm® Dragonwing™ QRB2210 (MPU) e o STM32U585 (MCU) comunicam através da Arduino Bridge, uma
camada de Chamada de Procedimento Remoto (RPC) baseada em software implementada tanto no lado Linux
como no lado MCU. A Bridge fornece uma API orientada a serviços que permite que qualquer um dos
processadores exponha serviços para o outro chamar, ao mesmo tempo que suporta notificações unidirecionais
para eventos assíncronos. Ela gerencia o encaminhamento de mensagens entre processadores e acomoda vários
transportes físicos. Através da sua API, a Bridge permite chamadas de função seguras, permitindo que sketches de
microcontroladores invoquem serviços Linux e recebam respostas estruturadas, ou enviem dados através de
notificações.
Se for necessário um indicador de hardware para uma placa carrier ou lógica externa, o firmware pode dedicar um
GPIO MPU de 1,8 V no JMISC ou um GPIO JCTL disponível como saída pronta ou de ativação. Este sinal pode ser
recebido num GPIO MCU através de circuitos compatíveis com o nível, tais como um deslocador de nível ou uma
configuração de dreno aberto com um resistor pull-up. O firmware define a função exata deste sinal.
Alternativamente, a atividade no transporte selecionado (USB CDC, UART ou SPI) pode servir como fonte de
ativação quando o MCU está no modo de suspensão
Os sinais GPIO do MPU operam no domínio de baixa tensão do processador da aplicação (1,8 V). Certifique-
se de que qualquer ligação ao microcontrolador seja compatível com o nível da sua tensão de E/S (3,3 V). Por
exemplo, utilize um nivelador ou uma configuração de dreno aberto com um pull-up para a tensão de E/S do
microcontrolador.
83 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
34 Aceleração Hardware
O UNO Q fornece aceleração de hardware para gráficos 3D e codificação/decodificação de vídeo através da GPU
Adreno 702 integrada, operando a 845 MHz.
34.1 Aceleração Gráfica
A GPU Adreno 702 fornece renderização de gráficos 3D acelerada por hardware através de controladores Mesa de
código aberto. As aplicações podem aceder à aceleração da GPU através de APIs gráficas padrão, incluindo
OpenGL, OpenGL ES, Vulkan e OpenCL.
|             |             | Suporte de | Versão atual do |                     |
| ----------- | ----------- | ---------- | --------------- | ------------------- |
| API gráfica | Controlador |            |                 | Nome do dispositivo |
|             |             | hardware   | controlador     |                     |
Desktop
|     | freedreno | -   | 3.1 | FD702 |
| --- | --------- | --- | --- | ----- |
OpenGL
| OpenGL ES | freedreno | 3.1 | 3.1 | FD702 |
| --------- | --------- | --- | --- | ----- |
Turnip Adreno (TM)
| Vulkan | turnip | 1.1 | 1.0.318 |     |
| ------ | ------ | --- | ------- | --- |
702
| OpenCL | Mesa | 2.0 | 2.0 | -   |
| ------ | ---- | --- | --- | --- |
A GPU Adreno 702 apresenta uma arquitetura de memória unificada, partilhando a RAM do sistema com a CPU
para transferência de dados. Suporta endereçamento de memória de 64 bits e oferece recursos de renderização
direta para um desempenho gráfico ideal.
| Parâmetro             |     |     | Especificação |     |
| --------------------- | --- | --- | ------------- | --- |
| Frequência do relógio |     |     | 845 MHz       |     |
Arquitetura de memória Unificada (partilhada com a RAM do sistema)
| Memória de vídeo disponível             |     |     | 1740 MB              |     |
| --------------------------------------- | --- | --- | -------------------- | --- |
| Endereçamento de memória                |     |     | 64 bits              |     |
| Renderização direta                     |     |     | Sim                  |     |
| Tamanho máximo da textura 2D            |     |     | 16384 × 16384 pixels |     |
| Tamanho máximo da textura 3D            |     |     | 2048³ voxels         |     |
| Tamanho máximo do mapa cúbico           |     |     | 16384 × 16384 pixels |     |
| Linguagem de sombreamento OpenGL (GLSL) |     |     | 1.40                 |     |
| Linguagem de sombreamento OpenGL ES     |     |     | 3.10 ES              |     |
A pilha gráfica Mesa oferece suporte para extensões e recursos OpenGL padrão. Aplicações que utilizam OpenGL,
OpenGL ES ou Vulkan utilizarão automaticamente a aceleração de hardware sem configuração adicional. Utilitários
gráficos padrão, como mesa-utils e vulkan-tools, funcionam imediatamente no UNO Q.
Observação: Os controladores OpenGL e Vulkan estão disponíveis através dos controladores Mesa de
código aberto freedreno (OpenGL/OpenGL ES) e turnip (Vulkan), proporcionando transparência e suporte
da comunidade. Embora o hardware Adreno 702 seja compatível com Vulkan 1.1, a implementação atual do
controlador oferece Vulkan 1.0.318. Não há exemplos específicos do UNO Q para OpenGL ou Vulkan. No
| 84 / 109 |     |     | Arduino® UNO Q | Modified: 26/06/2026 |
| -------- | --- | --- | -------------- | -------------------- |

Arduino® UNO Q
entanto, os utilitários padrão do Mesa e os exemplos do projeto Mesa podem ser usados como
referência.
34.2 Aceleração Vídeo
A GPU Adreno 702 inclui codificadores e descodificadores de vídeo de hardware dedicados acessíveis através da
API V4L2 (Video4Linux2) através dos dispositivos /dev/video0 e /dev/video1. A aceleração de hardware
está disponível para os seguintes codecs de vídeo:
Codec Codificação Decodificação Elemento GStreamer
H.264 (AVC) Sim Sim v4l2h264enc / v4l2h264dec
H.265 (HEVC) Sim Sim v4l2h265enc / v4l2h265dec
VP9 Não Sim v4l2vp9dec
O codificador e descodificador de vídeo de hardware descarregam as tarefas de compressão e descompressão da
CPU para hardware dedicado, permitindo um processamento de vídeo em tempo real eficiente. Isto reduz o
consumo de energia do sistema e permite que a CPU se concentre na lógica da aplicação. A aceleração de
hardware está disponível para resoluções de até 1920×1080 (Full HD), incluindo formatos comuns como 720p
(1280×720).
34.2.1 Integração GStreamer
A abordagem recomendada para aceder à aceleração de vídeo por hardware é através do GStreamer, que fornece
uma interface de pipeline de alto nível para os dispositivos V4L2. Os seguintes elementos do GStreamer fornecem
processamento de vídeo acelerado por hardware:
Para decodificação H.264, o seguinte pipeline pode ser utilizado:
gst-launch-1.0 filesrc location=videos/xxxxx.mp4 \
! qtdemux name=demux demux.video_0 ! queue ! h264parse ! v4l2h264dec \
! videoconvert ! autovideosink
Para a descodificação H.265, pode ser utilizado o seguinte pipeline:
gst-launch-1.0 filesrc location=videos/xxxxx.mp4 \
! qtdemux name=demux demux.video_0 ! queue ! h265parse ! v4l2h265dec \
! videoconvert ! autovideosink
Para decodificação VP9, o seguinte pipeline pode ser utilizado:
gst-launch-1.0 filesrc location=videos/xxxxx.webm \
! matroskademux ! queue ! v4l2vp9dec \
! videoconvert ! autovideosink
Para codificação H.264, pode-se utilizar o seguinte pipeline:
gst-launch-1.0 videotestsrc num-buffers=30 \
! video/x-raw,width=1280,height=720,framerate=30/1 \
! v4l2h264enc ! h264parse ! mp4mux ! filesink location=/tmp/output.mp4
85 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
Para codificação H.265, pode-se utilizar o seguinte pipeline:
gst-launch-1.0 videotestsrc num-buffers=30 \
! video/x-raw,width=1920,height=1080,framerate=30/1 \
! v4l2h265enc ! h265parse ! mp4mux ! filesink location=/tmp/output.mp4
Para codificação e descodificação simultâneas, pode ser utilizado o seguinte pipeline:
gst-launch-1.0 -v videotestsrc num-buffers=1000 \
! video/x-raw,format=NV12,width=1280,height=720,framerate=30/1 \
! v4l2h264enc capture-io-mode=4 output-io-mode=2 ! h264parse \
! v4l2h264dec capture-io-mode=4 output-io-mode=2 ! videoconvert \
! autovideosink
Acesso para desenvolvedores: Os dispositivos de vídeo V4L2 são acessíveis por meio de APIs padrão do
Linux, permitindo a integração direta em aplicações C/C++ usando libv4l2 ou por meio de frameworks de
nível superior, como GStreamer, FFmpeg ou OpenCV com suporte de backend V4L2.
34.3 Suporte a OpenCL
O suporte a OpenCL 2.0 está disponível por meio da implementação Mesa, permitindo computação GPU de uso
geral (GPGPU) para tarefas de processamento paralelo, computação científica e operações computacionais
intensivas. Os recursos OpenCL do Adreno 702 permitem transferir cargas de trabalho computacionais intensivas
da CPU para a GPU, melhorando o desempenho.
86 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
35 Periféricos
Periféricos UNO Q
JDIGITAL (A2) (JDIGITAL1) / JANALOG (A3) (JANALOG1): GPIO de 3,3 V com suporte para entradas SPI, UART,
CAN, PWM e ADC. As entradas analógicas são referenciadas a VREF+ no trilho de 3,3 V. A faixa de entrada
válida é de 0 V a VREF+. Alguns pinos do STM32U585 toleram 5 V no modo digital; no entanto, quando
configurados como ADC ou qualquer função analógica (como A0 a A5), eles não toleram 5 V e não devem
exceder VDD + 0,3 V. Use condicionamento externo, como um divisor de tensão ou buffer, para tensões
mais altas. Para A4/A5 quando usados como I2C3 (PC1/PC0), use pull-ups apenas para 3,3 V. Além disso, ~D3
(PB0) usa uma estrutura de E/S do tipo TT e é tolerante a 3,6 V; não é tolerante a 5 V em nenhum modo,
incluindo o digital.
Conector QWIIC (A4) (QWIIC1): Barramento I²C adicional (lógica de 3,3 V). Mapeia como PD13 (I2C4_SDA) e
PD12 (I2C4_SCL). Garante compatibilidade plug-and-play com nós Modulino® e sensores e atuadores de
terceiros.
JSPI (A5) (JSPI1): Conector SPI de 3,3 V para periféricos que fornece sinais MOSI, MISO e SCLK, com seleção de
chip disponível através de um pino GPIO em JDIGITAL/JMISC. Os pinos utilizam configuração do tipo
STM32U585 FT com MISO em PC2, MOSI em PC3 e SCK em PD1. São tolerantes a 5 V como entradas ou em
dreno aberto, enquanto as saídas conduzem 3,3 V. Adicione mudança de nível se for necessário um limiar de
entrada de 5 V ou sinalização bidirecional de 5 V. Inclui um pino de alimentação 5V_SYS.
JMEDIA (B2) (JMEDIA1): Sinais de câmara e ecrã de quatro vias no domínio de 1,8 V (MIPI-CSI-2 e MIPI-DSI).
JMISC (B1) (JMISC): Conector de função mista que combina sinais MCU de 3,3 V e sinais MPU de 1,8 V. Fornece
barramento MCU PSSI (câmara paralela), pinos de teste SDMMC1, TRACE, I2C4, MCO/CRS_SYNC e pinos
analógicos OPAMP1. Além disso, ele divide o áudio (Mic2, Headphone L/R+REF, LineOut P/M, Earpiece P/R,
87 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
HS_DET) e os trilhos de alimentação (+3V3, +5V_USB, +1V8, VBAT e VCOIN para uso do sistema). Observe os
domínios de tensão: os pinos MCU são 3,3 V, os GPIO MPU são 1,8 V.
JCTL (A1) (JCTL1): Pinos do modo de inicialização, reinicialização e sinais de ativação de baixa potência (lógica
de 1,8 V).
SE4 UART é a consola do sistema (shell UART). É separada dos UARTs da aplicação e não deve ser reutilizada para
E/S do utilizador. Opera no domínio de E/S de 1,8 V da MPU.
Não utilize as linhas Qualcomm Dragonwing™ QRB2210 reservadas para I²C, JMEDIA CCI (Camera Control Interface)
ou MI2S0 (barramento de áudio I²S) como E/S de uso geral. Estes sinais são dedicados à interface, operam a 1,8 V e
estão reservados na árvore de dispositivos Linux. Os conectores expõem-nos apenas para essas funções.
35.1 JMISC (B1) (JMISC1) - Mapa De Pin
Pino
| Pin Designação |     | Domínio | Notas |     |
| -------------- | --- | ------- | ----- | --- |
MCU/SoC
| 1 MCU_PSSI_D0      | PC6  | 3,3 V MCU      | PSSI D0                 |                      |
| ------------------ | ---- | -------------- | ----------------------- | -------------------- |
| 2 MCU_SDMMC1_CMD   | PD2  | 3,3 V MCU      | SDMMC1 CMD / teste      |                      |
| 3 MCU_PSSI_D1      | PC7  | 3,3 V MCU      | PSSI D1                 |                      |
| 4 MCU_TRACE_CLK    | PE2  | 3,3 V MCU      | Relógio de rastreamento |                      |
| 5 MCU_PSSI_D2      | PC8  | 3,3 V MCU      | PSSI D2                 |                      |
| 6 MCU_TRACE_D0     | PE3  | 3,3 V MCU      | Dados de rastreamento 0 |                      |
| 7 MCU_PSSI_D3      | PC9  | 3,3 V MCU      | PSSI D3                 |                      |
| 8 MCU_TRACE_D2     | PE5  | 3,3 V MCU      | Dados de rastreamento 2 |                      |
| 9 MCU_PSSI_D4      | PE4  | 3,3 V MCU      | PSSI D4                 |                      |
| 10 MCU_TRACE_D3    | PE6  | 3,3 V MCU      | Dados de rastreamento 3 |                      |
| 11 MCU_PSSI_D5     | PI4  | 3,3 V MCU      | PSSI D5                 |                      |
| 12 MCU_PE7         | PE7  | 3,3 V MCU      | GPIO                    |                      |
| 13 MCU_PSSI_D6     | PI6  | 3,3 V MCU      | PSSI D6                 |                      |
| 14 MCU_PE8         | PE8  | 3,3 V MCU      | GPIO                    |                      |
| 15 MCU_PSSI_D7     | PI7  | 3,3 V MCU      | PSSI D7                 |                      |
| 16 MCU_I2C4_SCL    | PF14 | 3,3 V MCU      | I²C4 SCL                |                      |
| 17 MCU_PSSI_PDCK   | PD9  | 3,3 V MCU      | Relógio PSSI            |                      |
| 18 MCU_I2C4_SDA    | PF15 | 3,3 V MCU      | I²C4 SDA                |                      |
| 19 MCU_PSSI_RDY    | PI5  | 3,3 V MCU      | PSSI pronto             |                      |
| 20 MCU_OPAMP1_VOUT | PA3  | Analógico      | OpAmp1 VOUT             |                      |
| 21 MCU_PSSI_DE     | PD8  | 3,3 V MCU      | PSSI dados ativados     |                      |
| 22 MCU_OPAMP1_VINP | PA0  | Analógico      | OpAmp1 VINP             |                      |
| 23 MCU_MCO         | PA8  | 3,3 V MCU      | Saída do relógio MCU    |                      |
| 24 MCU_OPAMP1_VINM | PA1  | Analógico      | OpAmp1 VINM             |                      |
| 25 MCU_CRS_SYNC    | PA10 | 3,3 V MCU      | Sincronização CRS       |                      |
| 26 GND             | -    | Alimentação    | Terra                   |                      |
| 27 GND             | -    | Alimentação    | Terra                   |                      |
| 28 EAR_P_R         | -    | Analógico      | Áudio auricular P_R     |                      |
| 29 MIC2_INP        | -    | Analógico      | Mic2 IN+                |                      |
| 88 / 109           |      | Arduino® UNO Q |                         | Modified: 26/06/2026 |

Arduino® UNO Q
Pino
| Pin Designação |     | Domínio | Notas |     |
| -------------- | --- | ------- | ----- | --- |
MCU/SoC
| 30 EAR_M_R         | -   | Analógico   | Áudio M_R                     |     |
| ------------------ | --- | ----------- | ----------------------------- | --- |
| 31 MIC2_INM        | -   | Analógico   | Mic2 IN−                      |     |
| 32 LINEOUT_P       | -   | Analógico   | Saída de linha P              |     |
| 33 MIC2_BIAS       | -   | Analógico   | Polarização do microfone 2    |     |
| 34 LINEOUT_M       | -   | Analógico   | Saída de linha M              |     |
| 35 GND             | -   | Alimentação | Terra                         |     |
| 36 HPH_L           | -   | Analógico   | Auscultadores L               |     |
| 37 SOC_GPIO_0_SE0  | -   | 1,8 V MPU   | SoC GPIO 0 (SE0)              |     |
| 38 HPH_R           | -   | Analógico   | Auscultadores R               |     |
| 39 SOC_GPIO_1_SE0  | -   | 1,8 V MPU   | SoC GPIO 1 (SE0)              |     |
| 40 HPH_REF         | -   | Analógico   | REF dos auscultadores         |     |
| 41 SOC_GPIO_2_SE0  | -   | 1,8 V MPU   | SoC GPIO 2 (SE0)              |     |
| 42 HS_DET          | -   | Analógico   | Detecção de auscultadores     |     |
| 43 SOC_GPIO_3_SE0  | -   | 1,8 V MPU   | SoC GPIO 3 (SE0)              |     |
| 44 GND             | -   | Alimentação | Terra                         |     |
| 45 SOC_GPIO_86_SE0 | -   | 1,8 V MPU   | SoC GPIO 86 (SE0)             |     |
| 46 SOC_GPIO_98     | -   | 1,8 V MPU   | SoC GPIO 98                   |     |
| 47 SOC_GPIO_82_SE0 | -   | 1,8 V MPU   | SoC GPIO 82 (SE0)             |     |
| 48 SOC_GPIO_99     | -   | 1,8 V MPU   | SoC GPIO 99                   |     |
| 49 SOC_GPIO_18     | -   | 1,8 V MPU   | SoC GPIO 18                   |     |
| 50 SOC_GPIO_100    | -   | 1,8 V MPU   | SoC GPIO 100                  |     |
| 51 SOC_GPIO_28     | -   | 1,8 V MPU   | SoC GPIO 28                   |     |
| 52 SOC_GPIO_101    | -   | 1,8 V MPU   | SoC GPIO 101                  |     |
| 53 +3V3 (OUT)      | -   | Alimentação | Saída de alimentação de 3,3 V |     |
| 54 +5V_USB (OUT)   | -   | Alimentação | Saída de alimentação de 5 V   |     |
| 55 +3V3 (OUT)      | -   | Alimentação | Saída de alimentação de 3,3 V |     |
| 56 +5V_USB (OUT)   | -   | Alimentação | Saída de alimentação de 5 V   |     |
| 57 +1V8 (ENTRADA)  | -   | Alimentação | Entrada de 1,8 V              |     |
| 58 GND             | -   | Alimentação | Terra                         |     |
59 VCOIN (ENTRADA) - Alimentação Tensão do sistema (PMIC RTC)
Tensão do sistema (reservada para o design do sistema
| 60 VBAT (OUT) | -   | Alimentação |     |     |
| ------------- | --- | ----------- | --- | --- |
e funcionalidades futuras)
Nota: As linhas GPIO SoC no JMISC são dedicadas à interface (não são GPIO do fabricante). As MCU têm
lógica de 3,3 V, as MPU têm lógica de 1,8 V e o áudio/microfone são analógicos.
| 89 / 109 |     | Arduino® UNO Q |     | Modified: 26/06/2026 |
| -------- | --- | -------------- | --- | -------------------- |

Arduino® UNO Q
35.2 JMEDIA (B2) (JMEDIA1) - Mapa De Pin
| Pin Designação    | Domínio     | Notas         |     |
| ----------------- | ----------- | ------------- | --- |
| 1 GND             | Alimentação | Terra         |     |
| 2 GND             | Alimentação | Terra         |     |
| 3 MIPI_DSI0_CLK_M | MIPI D-PHY  | Relógio DSI − |     |
| 4 MIPI_DSI0_L1_P  | MIPI D-PHY  | DSI lane1 +   |     |
| 5 MIPI_DSI0_CLK_P | MIPI D-PHY  | Relógio DSI + |     |
| 6 MIPI_DSI0_L1_M  | MIPI D-PHY  | Pista DSI1 −  |     |
| 7 GND             | Alimentação | Terra         |     |
| 8 GND             | Alimentação | Terra         |     |
| 9 MIPI_DSI0_L2_M  | MIPI D-PHY  | DSI lane2 −   |     |
| 10 MIPI_DSI0_L0_P | MIPI D-PHY  | DSI lane0 +   |     |
| 11 MIPI_DSI0_L2_P | MIPI D-PHY  | DSI lane2 +   |     |
| 12 MIPI_DSI0_L0_M | MIPI D-PHY  | DSI lane0 −   |     |
| 13 GND            | Alimentação | Terra         |     |
| 14 GND            | Alimentação | Terra         |     |
| 15 MIPI_DSI0_L3_M | MIPI D-PHY  | DSI lane3 −   |     |
16 SOC_CAM_MCLK0 (GPIO_20) 1,8 V MPU Relógio mestre da câmara 0
| 17 MIPI_DSI0_L3_P | MIPI D-PHY | DSI lane3 + |     |
| ----------------- | ---------- | ----------- | --- |
18 SOC_CAM_MCLK1 (GPIO_21) 1,8 V MPU Relógio mestre da câmara 1
| 19 GND           | Alimentação | Terra         |     |
| ---------------- | ----------- | ------------- | --- |
| 20 GND           | Alimentação | Terra         |     |
| 21 CSI0_C0_LN0_M | MIPI D-PHY  | CSI0 dados0 − |     |
22 CCI_I2C_SDA1 (GPIO_29) 1,8 V MPU Controlo da câmara I²C SDA1
| 23 CSI0_B0_LN0_P | MIPI D-PHY | Dados CSI00 + |     |
| ---------------- | ---------- | ------------- | --- |
24 CCI_I2C_SCL1 (GPIO_30) 1,8 V MPU Controlo da câmara I²C SCL1
| 25 GND           | Alimentação    | Terra          |                      |
| ---------------- | -------------- | -------------- | -------------------- |
| 26 GND           | Alimentação    | Terra          |                      |
| 27 CSI0_B1_LN1_M | MIPI D-PHY     | Dados CSI01 −  |                      |
| 28 CSI1_B2_LN3_P | MIPI D-PHY     | Dados CSI13 +  |                      |
| 29 CSI0_A1_LN1_P | MIPI D-PHY     | Dados CSI01 +  |                      |
| 30 CSI1_C2_LN3_M | MIPI D-PHY     | Dados CSI13 −  |                      |
| 31 GND           | Alimentação    | Terra          |                      |
| 32 GND           | Alimentação    | Terra          |                      |
| 33 CSI0_A0_CLK_M | MIPI D-PHY     | CSI0 clock −   |                      |
| 34 CSI1_C1_LN2_P | MIPI D-PHY     | CSI1 data2 +   |                      |
| 35 CSI0_NC_CLK_P | MIPI D-PHY     | Relógio CSI0 + |                      |
| 36 CSI1_A2_LN2_M | MIPI D-PHY     | Dados CSI12 −  |                      |
| 37 GND           | Alimentação    | Terra          |                      |
| 38 GND           | Alimentação    | Terra          |                      |
| 39 CSI0_A2_LN2_M | MIPI D-PHY     | CSI0 dados2 −  |                      |
| 40 CSI1_NC_CLK_P | MIPI D-PHY     | CSI1 relógio + |                      |
| 90 / 109         | Arduino® UNO Q |                | Modified: 26/06/2026 |

Arduino® UNO Q
| Pin Designação   | Domínio     | Notas          |     |
| ---------------- | ----------- | -------------- | --- |
| 41 CSI0_C1_LN2_P | MIPI D-PHY  | Dados CSI02 +  |     |
| 42 CSI1_A0_CLK_M | MIPI D-PHY  | Relógio CSI1 − |     |
| 43 GND           | Alimentação | Terra          |     |
| 44 GND           | Alimentação | Terra          |     |
| 45 CSI0_C2_LN3_M | MIPI D-PHY  | CSI0 dados3 −  |     |
| 46 CSI1_A1_LN1_P | MIPI D-PHY  | CSI1 dados1 +  |     |
| 47 CSI0_B2_LN3_P | MIPI D-PHY  | Dados CSI0 3 + |     |
| 48 CSI1_B1_LN1_M | MIPI D-PHY  | Dados CSI1 1 − |     |
| 49 GND           | Alimentação | Terra          |     |
| 50 GND           | Alimentação | Terra          |     |
51 CCI_I2C_SCL0 (GPIO_23) 1,8 V MPU Controlo da câmara I²C SCL0
| 52 CSI1_B0_LN0_P | MIPI D-PHY | Dados CSI10 + |     |
| ---------------- | ---------- | ------------- | --- |
53 CCI_I2C_SDA0 (GPIO_22) 1,8 V MPU Controlo da câmara I²C SDA0
| 54 CSI1_C0_LN0_M | MIPI D-PHY  | Dados CSI10 −                 |     |
| ---------------- | ----------- | ----------------------------- | --- |
| 55 GND           | Alimentação | Terra                         |     |
| 56 GND           | Alimentação | Terra                         |     |
| 57 VIN (IN)      | Alimentação | Entrada 7-24 V                |     |
| 58 +3V3 (OUT)    | Alimentação | Saída de alimentação de 3,3 V |     |
| 59 VIN (IN)      | Alimentação | Entrada de 7-24 V             |     |
| 60 +3V3 (OUT)    | Alimentação | Saída de alimentação de 3,3 V |     |
Observação: as pistas MIPI CSI/DSI são pares diferenciais D-PHY e não E/S de uso geral. As linhas de controle
(CCI_I2C_*, SOC_CAM_MCLK*) são do domínio MPU de 1,8 V. VIN no JMEDIA é a entrada bruta de 7-24 V
(apenas alimentação).
| 91 / 109 | Arduino® UNO Q |     | Modified: 26/06/2026 |
| -------- | -------------- | --- | -------------------- |

Arduino® UNO Q
35.3 Qwiic (A4) (QWIIC1) - Mapa De Pin
|     | Pin Designação | Rede/Função | Domínio     | Notas |     |     |     |
| --- | -------------- | ----------- | ----------- | ----- | --- | --- | --- |
|     | 1 GND          | Terra       | Alimentação | -     |     |     |     |
2 +3V3 OUT PWR_3P3V Alimentação Alimentação para dispositivos Qwiic
|     | 3 SDA | PD13 (I2C4_SDA) | 3,3 V | -   |     |     |     |
| --- | ----- | --------------- | ----- | --- | --- | --- | --- |
|     | 4 SCL | PD12 (I2C4_SCL) | 3,3 V | -   |     |     |     |
35.4 JSPI (A5) (JSPI1) - Mapa De Pin
|     | Pin Designação | Rede/Função     |     | Domínio     | Notas              |     |     |
| --- | -------------- | --------------- | --- | ----------- | ------------------ | --- | --- |
|     | 1 MISO         | PC2 (SPI2_MISO) |     | 3,3 V       | -                  |     |     |
|     | 2 +5V          | 5V_USB_VBUS     |     | Alimentação | Apenas alimentação |     |     |
|     | 3 SCK          | PD1 (SPI2_SCK)  |     | 3,3 V       | -                  |     |     |
|     | 4 MOSI         | PC3 (SPI2_MOSI) |     | 3,3 V       | -                  |     |     |
|     | 5 RESET        | MCU_NRST        |     | 3,3 V       | -                  |     |     |
|     | 6 GND          | Terra           |     | Alimentação | -                  |     |     |
35.5 JCTL (A1) (JCTL1) - Mapa De Pin
| Pin | Designação   | Rede/Função            |     |     | Domínio     | Observações         |     |
| --- | ------------ | ---------------------- | --- | --- | ----------- | ------------------- | --- |
|     | 1 GND        | Terra                  |     |     | Alimentação | -                   |     |
|     | 2 USB_BOOT   | Bootstrap              |     |     | 1,8 V       | -                   |     |
|     | 3 VOL_DOWN   | GPIO_36                |     |     | 1,8 V       | GPIO                |     |
|     | 4 SOC_SE4_TX | Console UART TX (SE4)  |     |     | 1,8 V       | Console do sistema  |     |
|     | 5 VOL_UP     | GPIO_96                |     |     | 1,8 V       | GPIO                |     |
|     | 6 SOC_SE4_RX | Console UART RX (SE4)  |     |     | 1,8 V       | Console do sistema  |     |
|     | 7 GND        | Terra                  |     |     | Alimentação | -                   |     |
|     | 8 PMIC_RESET | Reinicialização PM4125 |     |     | 1,8 V       | -                   |     |
|     | 9 +1V8 OUT   | VREG_L15A_1P8V         |     |     | Alimentação | Referência de 1,8 V |     |
10 VBUS_DISABLE Desativação do interruptor de alimentação VBUS 1,8 V Controla o caminho VBUS
| 92 / 109 |     |     | Arduino® UNO Q |     |     |     | Modified: 26/06/2026 |
| -------- | --- | --- | -------------- | --- | --- | --- | -------------------- |

Arduino® UNO Q
35.6 JDIGITAL (A2) (JDIGITAL1) - Mapa De Pin
Pino
| Pino Designação | Funções | Domínio | Notas |     |
| --------------- | ------- | ------- | ----- | --- |
MCU
- USART1_RX
| 1 D0 | PB7 | 3,3 V | UART |     |
| ---- | --- | ----- | ---- | --- |
- TIM4_CH2
- USART1_TX
| 2 D1 | PB6 | 3,3 V | UART |     |
| ---- | --- | ----- | ---- | --- |
- TIM4_CH1
| 3 D2 | PB3 - TIM2_CH2 | 3,3 V | -   |     |
| ---- | -------------- | ----- | --- | --- |
- OPAMP2_OUTPUT
| 4 ~D3 | PB0 | 3.3 V | PWM / não é tolerante a 5 V |     |
| ----- | --- | ----- | --------------------------- | --- |
- TIM3_CH3
- FDCAN1_TX
| 5 D4 | PA12 | 3,3 V | -   |     |
| ---- | ---- | ----- | --- | --- |
- TIM1_ETR
- FDCAN1_RX
| 6 ~D5 | PA11 | 3,3 V | PWM |     |
| ----- | ---- | ----- | --- | --- |
- TIM1_CH4
| 7 ~D6  | PB1 - TIM3_CH4  | 3,3 V | PWM |     |
| ------ | --------------- | ----- | --- | --- |
| 8 D7   | PB2 - TIM8_CH4N | 3,3 V | -   |     |
| 9 D8   | PB4 - TIM3_CH1  | 3,3 V | -   |     |
| 10 ~D9 | PB8 - TIM4_CH3  | 3,3 V | PWM |     |
- SPI2_SS (Seleção de
Chip)
| 11 ~D10 | PB9 | 3,3 V | PWM |     |
| ------- | --- | ----- | --- | --- |
- TIM4_CH4
- SPI2_MOSI
| 12 ~D11 | PB15 | 3,3 V | PWM |     |
| ------- | ---- | ----- | --- | --- |
- TIM1_CH3N
- SPI2_MISO
| 13 D12 | PB14 | 3,3 V | -   |     |
| ------ | ---- | ----- | --- | --- |
- TIM1_CH2N
- SPI2_SCK
| 14 D13 | PB13 | 3,3 V | -   |     |
| ------ | ---- | ----- | --- | --- |
- TIM1_CH1N
| 15 GND | - - Terra | Alimentação | -   |     |
| ------ | --------- | ----------- | --- | --- |
Pino de referência analógica (não é um
| 16 AREF | - - Referência analógica | -   |     |     |
| ------- | ------------------------ | --- | --- | --- |
GPIO)
- I2C2_SDA
| 17 D20 | PB11 | 3,3 V | -   |     |
| ------ | ---- | ----- | --- | --- |
- TIM2_CH4
- I2C2_SCL
| 18 D21 | PB10 | 3,3 V | -   |     |
| ------ | ---- | ----- | --- | --- |
- TIM2_CH3
| 93 / 109 |     | Arduino® UNO Q |     | Modified: 26/06/2026 |
| -------- | --- | -------------- | --- | -------------------- |

Arduino® UNO Q
Todas as linhas do JDIGITAL operam com lógica de 3,3 V. A maioria dos pinos usa uma estrutura de E/S do
tipo FT e tolera 5 V como entrada. O D3 (PB0) usa uma estrutura de E/S do tipo TT e tolera apenas 3,6 V; não
apliques 5 V a este pino em nenhum modo.
35.7 JANALOG (A3) (JANALOG1) - Mapa De Pin
Pin de
| Pin Designação |     | Funções | Domínio | Notas |
| -------------- | --- | ------- | ------- | ----- |
rede/MCU
| 1 BOOT     | MCU_BOOT0 | - Bootstrap                   | 3,3 V       | -                 |
| ---------- | --------- | ----------------------------- | ----------- | ----------------- |
|            |           | - Referência de tensão de E/S |             | Apenas saída; não |
| 2 IOREF    | PWR_3P3V  |                               | Alimentação |                   |
|            |           | (espelha o trilho de 3,3 V)   |             | retroalimentar    |
| 3 RESET    | MCU_NRST  | - Reinicialização da MCU      | 3,3 V       | -                 |
| 4 +3V3 OUT | PWR_3P3V  | - Alimentação de 3,3 V        | Alimentação | -                 |
+5V USB
5 5V_USB_VBUS - Alimentação de 5 V (passagem) Alimentação Apenas alimentação
VBUS
| 6 GND | GND | - Terra | Alimentação | -   |
| ----- | --- | ------- | ----------- | --- |
| 7 GND | GND | - Terra | Alimentação | -   |
8 VIN IN DC_IN - Entrada de 7-24 V Alimentação Apenas alimentação
- Entrada ADC
|            |     |        | Analógico / | ADC direto / não |
| ---------- | --- | ------ | ----------- | ---------------- |
| 9 A0 / D14 | PA4 | - DAC0 |             |                  |
|            |     |        | 3,3 V       | tolerante a 5 V  |
- TIM2_CH1
- Entrada ADC
|             |     |        | Analógico / | ADC direto / não |
| ----------- | --- | ------ | ----------- | ---------------- |
| 10 A1 / D15 | PA5 | - DAC1 |             |                  |
|             |     |        | 3,3 V       | tolerante a 5 V  |
- TIM3_CH1
- Entrada ADC
Analógico /
| 11 A2 / D16 | PA6 | - OPAMP2_INPUT+ |     |     |
| ----------- | --- | --------------- | --- | --- |
3,3 V
- TIM3_CH2
- Entrada ADC
Analógico /
| 12 A3 / D17 | PA7 |     |     | -   |
| ----------- | --- | --- | --- | --- |
3,3 V
- OPAMP2_INPUT−
- Entrada ADC
Analógico /
| 13 A4 / D18 | PC1 | - I2C3_SDA |     | -   |
| ----------- | --- | ---------- | --- | --- |
3,3 V
- LPTIM1_CH1
- Entrada ADC
Analógico /
| 14 A5 / D19 | PC0 | - I2C3_SCL |     | -   |
| ----------- | --- | ---------- | --- | --- |
3,3 V
- LPTIM1_IN1
94 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
A0 (PA4) e A1 (PA5) são entradas ADC diretas do STM32U585 referenciadas a VREF+. Elas não são tolerantes a
5 V. A faixa de entrada válida é 0-VREF+ (≈3,3 V). O máximo absoluto no pino é VDD + 0,3 V,
aproximadamente 3,6 V. Acima deste nível, os díodos de proteção internos do MCU começam a conduzir. O
conector também fornece pinos de alimentação 5V_SYS e PWR_3P3V, que se destinam apenas à
alimentação. Não aplique 5 V a A0 ou A1. O IOREF está ligado ao trilho de 3,3 V (PWR_3P3V) e é fornecido
como referência/saída para blindagens. Não deve ser utilizado para alimentar energia de volta à placa.
36 Periféricos Alta Velocidade
USB-C: USB 3.1 com capacidades de troca de funções. Modo alternativo DisplayPort através da ponte ANX7625
DSI-para-DP. Os pares diferenciais SuperSpeed do conector são partilhados entre o modo alternativo DP e os
dados USB 3.1. Quando o modo alternativo DisplayPort está ativo, a velocidade dos dados USB é reduzida.
Câmara: Quatro vias MIPI-CSI-2 (1,8 V I/O).
Ecrã: MIPI-DSI de quatro vias para ANX7625 para DisplayPort Alt-Mode em USB-C. Ao operar no modo Single-
Board Computer (SBC), a placa suporta ecrãs Full HD (1920 × 1080p) com resolução ideal de 1280 × 720p.
Wireless: Wi-Fi® de banda dupla (802.11a/b/g/n/ac) e Bluetooth® 5.1 num módulo partilhado.
95 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
37 Operação Do Dispositivo
37.1 Introdução - Arduino App Lab
O Arduino App Lab [1] é um editor unificado que cria e executa projetos em ambos os processadores da placa. Um
projeto é um App que pode incluir:
Um programa Python® que é executado no sistema Linux (Qualcomm Dragonwing™ QRB2210)
Um sketch Arduino que é executado no microcontrolador (MCU) (STM32U585)
Brick opcional (serviços pré-empacotados, como modelos de IA, servidores web ou clientes API) que são
implementados juntamente com a App (também executados no sistema Linux).
Os aplicativos utilizam o Bridge para trocar dados entre o lado Linux e o microcontrolador.
O Arduino App Lab pode ser instalado no seu PC ou executado diretamente no UNO Q no modo Computador de
Placa Única. Para esta configuração, recomenda-se a variante LPDDR4X de 4 GB do UNO Q para garantir memória
suficiente para uma operação estável e aplicações que exigem muitos recursos. Para utilizar a placa:
Inicie um exemplo pronto a utilizar no Arduino App Lab, personalize-o de acordo com as suas necessidades ou
crie uma nova App a partir do zero utilizando o editor integrado.
Pressione o botão Run no Arduino App Lab [1].
O editor cria o componente Linux, grava o sketch da MCU, implementa qualquer Brick selecionado e inicia tudo
na placa.
Os registos de ambos os lados estão disponíveis no editor e pode iterar sem sair do Arduino App Lab.
Para a primeira configuração:
1. Instale o Arduino App Lab [1], inicie-o e conecte o UNO Q, utilize um cabo de dados USB-C para o modo
hospedado no PC ou simplesmente ligue a placa para o modo SBC.
2. A placa verificará automaticamente se há atualizações. Se houver atualizações disponíveis, será solicitado
que as instale. Quando a atualização estiver concluída, o Arduino App Lab [1] precisará ser reiniciado.
3. Durante a primeira configuração, será solicitado que forneça um nome e uma palavra-passe para o
dispositivo. Também será solicitado que forneça as credenciais Wi-Fi® da sua rede local.
4. Para testar a placa, navegue até um aplicativo de exemplo na seção "Examples" do Arduino App Lab[1] e
clique no botão "Run" no canto superior direito. Você também pode criar um novo aplicativo na seção
"App".
5. O status do App pode ser monitorado na guia do console do App.
Observação: No modo Hospedado no PC, é necessária uma conexão de dados USB para a configuração
inicial. Posteriormente, é possível utilizar o destino Rede através da LAN (SSH). No modo Computador de
placa única (SBC), não é necessário um link de dados USB para a configuração, basta ligar a placa e utilizar o
destino Rede assim que ela se juntar à sua rede. Para periféricos no modo SBC (teclado, rato, câmara USB,
microfone), utilize um dongle USB-C com capacidade de fornecimento de energia externa. Quando o
DisplayPort Alt-Mode está ativo, a velocidade dos dados USB é reduzida.
96 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
Utilize uma fonte e um cabo USB-C de 5 V / 3 A ou alimente a partir dos pinos de 5 V ou VIN, conforme especificado
na secção de alimentação de entrada (USB-C é apenas 5 V / VIN é 7-24 V).
A primeira inicialização normalmente leva de 20 a 30 segundos enquanto o Linux é iniciado. Aguarde a
sequência do LED de inicialização ou a animação da matriz de LED terminar antes de interagir com a placa.
37.2 Bricks
Bricks são blocos de construção modulares no Arduino App Lab que permitem ampliar a sua App sem precisar
escrever toda a infraestrutura subjacente. Cada Brick encapsula funcionalidades prontas, como integração de
sensores, modelos de IA, bases de dados ou interfaces de utilizador, que podem ser inseridas em um projeto. Os
Bricks típicos fornecem:
Um modelo de IA (por exemplo, classificação de objetos ou deteção de palavras-chave)
Uma interface de utilizador web ou serviço REST API
Uma integração com uma fonte de dados externa
Os Bricks são implementados juntamente com a App e geridos pelo lado Linux. O fluxo de trabalho típico é:
1. Crie um App no Arduino App Lab.
2. Selecione qualquer Brick que o App deva utilizar.
3. Adicione o seu código Python® (Linux) e/ou o seu sketch Arduino (MCU).
4. O Brick precisa ser importado para o seu ficheiro `main.py` e inicializado seguindo a API do Brick.
5. Pressione Run para implementar a aplicação Linux, atualizar a MCU e iniciar a sua aplicação juntamente
com os seus Brick.
6. A ferramenta Bridge lida com a troca de dados entre o Linux e o MCU.
Enquanto uma aplicação está vinculada e em execução, as interfaces USB podem estar ocupadas pelo
sistema. Utilize o Arduino App Lab [1] para implementar e monitorizar. Para utilizar ferramentas CLI externas
via USB, interrompa a aplicação ou desconecte a placa.
97 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
37.3 Hello World
Vamos programar o UNO Q com o clássico "Hello World" do Arduino - o exemplo Blink LED. Isso ajuda a verificar se
a placa está conectada corretamente ao Arduino App Lab.
1. Abra o Arduino App Lab. Ele inicia na secção Examples.
2. Se não estiver a utilizar o modo de computador de placa única, conecte o UNO Q ao seu PC.
3. Abra Blink LED. Reveja as notas do exemplo para ver como o App funciona.
4. Clique em Run e aguarde a conclusão do upload.
Agora deve ver o canal vermelho do LED RGB integrado acender por um segundo e, em seguida, apagar por um
segundo, repetidamente. O LED é acionado pelo microcontrolador STM32U585 através do Arduino sketch.
Pode começar com um App em branco ou utilizar um exemplo existente. Para o primeiro uso, recomenda-se o
exemplo Hello World para aprender a estrutura básica.
Sempre que executa uma aplicação, o sketch do microcontrolador é compilado e a aplicação Python® é
iniciada no sistema Linux. Dependendo da complexidade, isso pode demorar até um minuto.
37.4 Como Verificar Se O App Está Em Execução
Abra o Console no App Lab. Existem três guias:
Inicialização: registos da sequência de inicialização, incluindo compilação do MCU e implementação do Linux
Principal (Python®): saída do aplicativo Python® (print())
Sketch (Microcontrolador): saída serial do Arduino sketch(Serial.println())
Uma aplicação pode ser iniciada com sucesso, mas ainda assim apresentar problemas de tempo de execução.
Verifique se há erros no log do Python®. Se ocorrer um erro de compilação do sketch, o início será abortado.
98 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
37.5 Botão De Alimentação
O UNO Q inclui um botão liga/desliga (JBTN1) que pode ser utilizado para reiniciar a placa.
Botão de alimentação do UNO Q
Pressione longamente (≥ 5 s): reinicia o sistema Linux (MPU). Isso não corta a energia da placa.
Observação: uma reinicialização com pressão longa reinicia o ambiente Linux e pode interromper os App
em execução. Salve o trabalho e garanta o encerramento seguro dos processos externos, quando aplicável. A
placa inicializa automaticamente quando a energia é fornecida. Não é necessário pressionar o botão para
uma inicialização normal.
37.6 Recursos Online
Explore projetos da comunidade no Project Hub [3], navegue pela Biblioteca de Referência [4] para APIs suportadas
e encontre acessórios como sensores Qwiic, UNO Shield e placas carrier na Arduino Store [5].
99 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
38 Informações Mecânicas
A placa mede 68,58 mm × 53,34 mm, com as partes inferiores mantidas abaixo de 2 mm para que a placa possa ser
empilhada em bases de carrier. O contorno e o padrão de orifícios seguem e são compatíveis com o formato UNO.
|     | 3 mm | 8.5 mm |     |     |     |
| --- | ---- | ------ | --- | --- | --- |
1 mm
2x 3.01 mm
|     | 10.18 mm | 8.53 mm |     |     |     |
| --- | -------- | ------- | --- | --- | --- |
68.58 mm
|     | 15.24 mm           | 2x 2.54 mm |      |     |     |
| --- | ------------------ | ---------- | ---- | --- | --- |
|     | 2.05 mm 2x 1.02 mm |            | 5 mm |     |     |
0.73 mm
6.4 mm
17.78 mm
3.88 mm
|     |     | 4x R1.6 mm |     |     | 53.34 mm |
| --- | --- | ---------- | --- | --- | -------- |
38.5 mm
2x 2.5 mm
7.62 mm
2x 2.54 mm
2x 3.6 mm x 45°
|     | 13.97 mm |     | 7.43 mm | 2x 1.3 mm |     |
| --- | -------- | --- | ------- | --------- | --- |
12.45 mm
| 100 / 109 |     | Arduino® UNO Q |     |     | Modified: 26/06/2026 |
| --------- | --- | -------------- | --- | --- | -------------------- |

Arduino® UNO Q
Safety Information
Maintain a minimum separation distance of 20 cm between the device and the user during operation. The 5 GHz
frequency band may be subject to operational restrictions depending on the country of use.
Bulgarian (BG):
Поддържайте минимално разстояние от 20 см между устройството и потребителя по време на работа.
Честотната лента 5 GHz може да бъде обект на ограничения за използване в зависимост от държавата.
Croatian (HR):
Održavajte minimalnu udaljenost od 20 cm između uređaja i korisnika tijekom rada. Frekvencijski pojas od 5 GHz
može podlijegati ograničenjima ovisno o zemlji uporabe.
Czech (CS):
Udržujte minimální vzdálenost 20 cm mezi zařízením a uživatelem během provozu. Pásmo 5 GHz může podléhat
provozním omezením v závislosti na zemi použití.
Danish (DA):
Oprethold en minimumsafstand på 20 cm mellem enheden og brugeren under drift. 5 GHz-båndet kan være
underlagt driftsmæssige begrænsninger afhængigt af brugslandet.
Dutch (NL):
Houd tijdens gebruik een minimale afstand van 20 cm tussen het apparaat en de gebruiker aan. De 5GHz-band kan
onderhevig zijn aan gebruiksbeperkingen afhankelijk van het land van gebruik.
Estonian (ET):
Hoidke seadme ja kasutaja vahel töötamise ajal vähemalt 20 cm kaugust. 5 GHz sagedusribale võivad kehtida
kasutuspiirangud sõltuvalt kasutusriigist.
Finnish (FI):
Pidä laitteen ja käyttäjän välillä vähintään 20 cm etäisyys käytön aikana. 5 GHz taajuuskaistaan voi kohdistua
käyttörajoituksia käyttömaasta riippuen.
French (FR):
Maintenez une distance minimale de 20 cm entre l’appareil et l’utilisateur pendant son fonctionnement. La bande
de fréquences 5 GHz peut être soumise à des restrictions d’utilisation selon le pays.
German (DE):
Halten Sie während des Betriebs einen Mindestabstand von 20 cm zwischen dem Gerät und dem Benutzer ein. Das
5‐GHz‐Frequenzband kann je nach Einsatzland Nutzungsbeschränkungen unterliegen.
Greek (EL):
Διατηρείτε ελάχιστη απόσταση 20 cm μεταξύ της συσκευής και του χρήστη κατά τη λειτουργία. Η ζώνη
συχνοτήτων 5 GHz ενδέχεται να υπόκειται σε περιορισμούς ανάλογα με τη χώρα χρήσης.
101 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
Hungarian (HU):
A működés során tartson legalább 20 cm távolságot az eszköz és a felhasználó között. Az 5 GHz-es frekvenciasáv
használata országtól függően korlátozott lehet.
Irish (GA):
Coinnigh ar a laghad fad 20 cm idir an gléas agus an t‐úsáideoir le linn úsáide. D’fhéadfadh srianta oibriúcháin a
bheith ar an mbanda minicíochta 5 GHz ag brath ar an tír.
Italian (IT):
Mantenere una distanza minima di 20 cm tra il dispositivo e l’utente durante il funzionamento. La banda di
frequenza a 5 GHz può essere soggetta a restrizioni operative a seconda del paese.
Latvian (LV):
Uzturiet vismaz 20 cm attālumu starp ierīci un lietotāju darbības laikā. 5 GHz frekvenču joslai var būt izmantošanas
ierobežojumi atkarībā no valsts.
Lithuanian (LT):
Naudojimo metu laikykite bent 20 cm atstumą tarp įrenginio ir naudotojo. 5 GHz dažnių juostai gali būti taikomi
naudojimo apribojimai priklausomai nuo šalies.
Maltese (MT):
Żomm distanza minima ta’ 20 cm bejn l-apparat u l-utent waqt l-użu. Il-medda tal-frekwenza 5 GHz tista’ tkun
soġġetta għal restrizzjonijiet skont il-pajjiż.
Polish (PL):
Podczas pracy zachowaj minimalną odległość 20 cm między urządzeniem a użytkownikiem. Pasmo częstotliwości 5
GHz może podlegać ograniczeniom w zależności od kraju użytkowania.
Portuguese (PT):
Mantenha uma distância mínima de 20 cm entre o dispositivo e o utilizador durante o funcionamento. A banda de
frequência de 5 GHz pode estar sujeita a restrições de utilização dependendo do país.
Romanian (RO):
Mențineți o distanță minimă de 20 cm între dispozitiv și utilizator în timpul funcționării. Banda de frecvență de 5
GHz poate face obiectul unor restricții în funcție de țara de utilizare.
Slovak (SK):
Počas prevádzky dodržiavajte minimálnu vzdialenosť 20 cm medzi zariadením a používateľom. Pásmo 5 GHz môže
podliehať prevádzkovým obmedzeniam v závislosti od krajiny použitia.
Slovenian (SL):
Med delovanjem ohranjajte najmanj 20 cm razdalje med napravo in uporabnikom. Pas frekvenc 5 GHz je lahko
omejen glede na državo uporabe.
Spanish (ES):
102 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
Mantenga una distancia mínima de 20 cm entre el dispositivo y el usuario durante su funcionamiento. La banda de
frecuencia de 5 GHz puede estar sujeta a restricciones según el país de uso.
Swedish (SV):
Håll ett minsta avstånd på 20 cm mellan enheten och användaren under drift. 5 GHz-bandet kan vara föremål för
driftbegränsningar beroende på användningsland.
Certifications
39 RED / UK
CE Europe – EU Declaration of Conformity
Arduino S.r.l tímto prohlašuje, že tento Radiolan je ve shodě se základními požadavky a
Česky [Czech]
dalšími příslušnými ustanoveními směrnice 2014/53/EU.
Undertegnede Arduino S.r.l erklærer herved, at følgende udstyr Radiolan overholder de
Dansk [Danish]
væsentlige krav og øvrige relevante krav i direktiv 2014/53/EU.
Hiermit erklärt Arduino S.r.l dass sich das Gerät Radiolan in Übereinstimmung mit den
Deutsch
grundlegenden Anforderungen und den übrigen einschlägigen Bestimmungen der Richtlinie
[German]
2014/53/EU befindet.
Käesolevaga kinnitab Arduino S.r.l seadme Radiolan vastavust direktiivi 2014/53/EU
Eesti [Estonian]
põhinõuetele ja nimetatud direktiivist tulenevatele teistele asjakohastele sätetele.
Hereby, Arduino S.r.l, declares that this Radiolan is in compliance with the essential
English
requirements and other relevant provisions of Directive 2014/53/EU.
Español Por medio de la presente Arduino S.r.l declara que el Radiolan cumple con los requisitos
[Spanish] esenciales y cualesquiera otras disposiciones aplicables o exigibles de la Directiva 2014/53/EU.
ΜΕ ΤΗΝ ΠΑΡΟΥΣΑ Arduino S.r.l ΔΗΛΩΝΕΙ ΟΤΙ Radiolan ΣΥΜΜΟΡΦΩΝΕΤΑΙ ΠΡΟΣ ΤΙΣ
Ελληνική [Greek]
ΟΥΣΙΩΔΕΙΣ ΑΠΑΙΤΗΣΕΙΣ ΚΑΙ ΤΙΣ ΛΟΙΠΕΣ ΣΧΕΤΙΚΕΣ ΔΙΑΤΑΞΕΙΣ ΤΗΣ ΟΔΗΓΙΑΣ 2014/53/EU.
Par la présente Arduino S.r.l déclare que l'appareil Radiolan est conforme aux exigences
Français [French]
essentielles et aux autres dispositions pertinentes de la directive 2014/53/EU.
Íslenska Hér með lýsir Arduino S.r.l yfir því að Radiolan er í samræmi við grunnkröfur og aðrar kröfur,
[Icelandic] sem gerðar eru í tilskipun 2014/53/EU.
Con la presente Arduino S.r.l dichiara che questo Radiolan è conforme ai requisiti essenziali
Italiano [Italian]
ed alle altre disposizioni pertinenti stabilite dalla direttiva 2014/53/EU.
Ar šo Arduino S.r.l deklarē, ka Radiolan atbilst Direktīvas 2014/53/EU būtiskajām prasībām un
Latviski [Latvian]
citiem ar to saistītajiem noteikumiem.
Lietuvių Šiuo Arduino S.r.l deklaruoja, kad šis Radiolan atitinka esminius reikalavimus ir kitas
[Lithuanian] 2014/53/EU Direktyvos nuostatas.
Hawnhekk, Arduino S.r.l, jiddikjara li dan Radiolan jikkonforma mal-ħtiġijiet essenzjali u ma
Malti [Maltese]
provvedimenti oħrajn relevanti li hemm fid-Dirrettiva 2014/53/EU.
Magyar Alulírott, Arduino S.r.l nyilatkozom, hogy a Radiolan megfelel a vonatkozó alapvetõ
[Hungarian] követelményeknek és az 2014/53/EU irányelv egyéb elõírásainak.
Nederlands Hierbij verklaart Arduino S.r.l dat het toestel Radiolan in overeenstemming is met de
[Dutch] essentiële eisen en de andere relevante bepalingen van richtlijn 2014/53/EU.
Norsk Arduino S.r.l erklærer herved at utstyret Radiolan er i samsvar med de grunnleggende krav og
[Norwegian] øvrige relevante krav i direktiv 2014/53/EU.
103 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
CE Europe – EU Declaration of Conformity
Niniejszym Arduino S.r.l oświadcza, że Radiolan jest zgodny z zasadniczymi wymogami oraz
Polski [Polish]
pozostałymi stosownymi postanowieniami Dyrektywy 2014/53/EU.
Português Arduino S.r.l declara que este Radiolan está conforme com os requisitos essenciais e outras
[Portuguese] disposições da Directiva 2014/53/EU.
Slovensko Arduino S.r.l izjavlja, da je ta Radiolan v skladu z bistvenimi zahtevami in ostalimi relevantnimi
[Slovenian] določili direktive 2014/53/EU.
Slovensky Arduino S.r.l týmto vyhlasuje, že Radiolan spĺňa základné požiadavky a všetky príslušné
[Slovak] ustanovenia Smernice 2014/53/EU.
Arduino S.r.l vakuuttaa täten että Radiolan tyyppinen laite on direktiivin 2014/53/EU
Suomi [Finnish]
oleellisten vaatimusten ja sitä koskevien direktiivin muiden ehtojen mukainen.
Svenska Härmed intygar Arduino S.r.l att denna Radiolan står I överensstämmelse med de väsentliga
[Swedish] egenskapskrav och övriga relevanta bestämmelser som framgår av direktiv 2014/53/EU.
UK United Kingdom – UKCA Declaration of Conformity
Hereby, Arduino S.r.l, declares that this Radiolan is in compliance with the essential
United Kingdom
requirements and other relevant provisions of The Redio Equipment Regulations 2017.
The full text of the EU and UKCA declaration of conformity is available at the following internet address:
https://docs.arduino.cc/certifications/
Requirements in:
Belgium (BE), Bulgaria (BG), Czech Republic (CZ), Denmark (DK), Germany (DE), Iceland (IS), Estonia (EE), Ireland (IE),
Greece (EL), Spain (ES), France (FR), Croatia (HR), Italy (IT), Cyprus (CY), Latvia (LV), Liechtenstein (LI), Lithuania (LT),
Luxembourg (LU), Hungary (HU), Malta (MT), Netherlands (NL), Norway (NO), Austria (AT), Poland (PL), Portugal (PT),
Romania (RO), Slovenia (SI), Slovakia (SK), Turkey (TR), Finland (FI), Sweden (SE), Switzerland (CH), United Kingdom
(North Irland) (UK(NI)), and United Kingdom (UK).
Operations in the 5.15-5.35GHz band are restricted to indoor usage only.
This equipment should be installed and operated with a minimum distance of 20 cm between the radiator and your
body.
104 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
39.1 Radio Equipment Information (RED Compliance)
This radio equipment operates in the following frequency bands and with the maximum radio-frequency power
indicated below:
| Radio Technology            | Frequency Band    | Maximum Transmit Power |     |
| --------------------------- | ----------------- | ---------------------- | --- |
| Bluetooth® Classic          | 2400 - 2483.5 MHz | 15 dBm                 |     |
| Bluetooth® Low Energy (BLE) | 2400 - 2483.5 MHz | 9.5 dBm                |     |
| Wi-Fi® 2.4 GHz              | 2400 - 2483.5 MHz | 19.59 dBm EIRP         |     |
| Wi-Fi® 5 GHz                | 5150 - 5350 MHz   | 17.64 dBm EIRP         |     |
| Wi-Fi® 5 GHz                | 5470 - 5725 MHz   | 17.64 dBm EIRP         |     |
| Wi-Fi® 5 GHz                | 5725 - 5850 MHz   | 17.64 dBm EIRP         |     |
| Wi-Fi® 5 GHz (upper band)   | 5725 - 5875 MHz   | 13.95 dBm EIRP         |     |
In accordance with EU regulations (RED Directive 2014/53/EU), the use of the 5 GHz band may be subject to national
restrictions.
40 FCC
FCC compliance information
This device complies with Part 15 of the FCC Rules. Operation is subject to the following two conditions: (1) this
device may not cause harmful interference, and (2) this device must accept any interference received, including
interference that may cause undesired operation.
This product does not contain any user serviceable components. Any unauthorized product changes or
modifications will invalidate warranty and all applicable regulatory certifications and approvals, including authority
to operate this device.
FCC Part 15 Digital Emissions Compliance
We Arduino S.r.l. - Via Andrea Appiani 25, 20900 Monza (Italy), declare under our sole responsibility that the product
Arduino® UNO Q complies with Part 15 of the FCC Rules. Operation is subject to the following two conditions: (1)
this device may not cause harmful interference, and (2) this device must accept any interference received, including
interference that may cause undesired operation.
WARNING: This equipment has been tested and found to comply with the limits for a Class B digital device,
pursuant to Part 15 of the FCC Rules. These limits are designed to provide reasonable protection against harmful
interference in a residential installation. This equipment generates and radiates radio frequency energy and, if not
installed and used in accordance with the instructions, may cause harmful interference to radio communications.
However, there is no guarantee that interference will not occur in a particular installation. If this equipment does
cause harmful interference to radio or television reception, which can be determined by turning the equipment off
and on, the user is encouraged to try to correct the interference by one or more of the following measures:
Reorient or relocate the receiving antenna.
Increase the separation between the equipment and receiver.
Connect the equipment into an outlet on a circuit different from the one the receiver is connected to.
Consult the dealer or an experienced radio/TV technician for help.
| 105 / 109 | Arduino® UNO Q |     | Modified: 26/06/2026 |
| --------- | -------------- | --- | -------------------- |

Arduino® UNO Q
The user may find the following booklet prepared by the Federal Communications Commission helpful:
The Interference Handbook
This booklet is available from the U.S. Government Printing Office, Washington, D.C. 20402. Stock No.004-000-
00345-4.
Radiation Exposure Statement
1. This transmitter must not be co-located or operating in conjunction with any other antenna or transmitter.
2. This equipment complies with RF radiation exposure limits set forth for an uncontrolled environment. This
equipment should be installed and operated, keeping the radiator at least 20cm or more away from the
person's body.
41 ISED
English:
This device complies with Canadian RSS-247. This device complies with Industry Canada license-exempt RSS
standard(s). Operation is subject to the following two conditions: (1) this device may not cause interference, and (2)
this device must accept any interference, including interference that may cause undesired operation of the device.
French :
Ce dispositif est conforme à la norme CNR-247 d'Industrie Canada applicable aux appareils radio exempts de
licence. Son fonctionnement est sujet aux deux conditions suivantes: (1) le dispositif ne doit pas produire de
brouillage préjudiciable, et (2) ce dispositif doit accepter tout brouillage reçu, y compris un brouillage susceptible de
provoquer un fonctionnement indésirable.
English:
Caution:
(i) the device for operation in the band 5150-5250 MHz is only for indoor use to reduce the potential for harmful
interference to co-channel mobile satellite systems;
French :
Avertissement :
Le guide d’utilisation des dispositifs pour réseaux locaux doit inclure des instructions précises sur les restrictions
susmentionnées, notamment :
(i) les dispositifs fonctionnant dans la bande 5 150-5 250 MHz sont réservés uniquement pour une utilisation à
l’intérieur afin de réduire les risques de brouillage préjudiciable aux systèmes de satellites mobiles utilisant les
mêmes canaux ;
Note: For 5GHz and/or when co-located with 5 GHz transmitters, the following statements should be
provided in the user information.
106 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
Radiation Exposure Statement
1. To comply with the Canadian RF exposure compliance requirements, this device and its antenna must not be
co-located or operating in conjunction with any other antenna or transmitter.
2. To comply with RSS 102 RF exposure compliance requirements, this equipment should be installed and
operated, keeping the radiator at least 20cm or more away from the person's body.
Déclaration d'exposition aux rayonnements
1. Pour se conformer aux exigences de conformité RF canadienne l'exposition, cet appareil et son antenne ne
doivent pas être co-localisés ou fonctionnant en conjonction avec une autre antenne ou transmetteur.
2. Pour se conformer aux exigences de conformité CNR 102 RF exposition, cet équipement doit être installé et
utilisé en maintenant le radiateur à au moins 20cm ou plus du corps de la personne.
42 MIC
5GHz band (W52, W53) Indoor use only. (Except for communication with high power radios and in vehicles at W52).
⽇本語:
5GHz 帯(W52, W53)は屋内利⽤に限る (⾼出⼒システムと通信する場合を除く)
43 SRRC
本设备包含型号核准代码为: ABX00162 - CMIIT ID: 26J996Q0A162 (M) / ABX00173 - CMIIT ID: 26J996Q0A173 (M) 的⽆线
电发射模块。
44 ICASA
English:
5GHz band (W52,W53): Indoor use only (except communicate to high power radio)
107 / 109 Arduino® UNO Q Modified: 26/06/2026

Arduino® UNO Q
45 NCC
根據 NCC LP0002 低功率射頻器材技術規範_章節3.8.2： 警語: 取得審驗證明之低功率射頻器材，⾮經核准，公司、商號或
使⽤者均不得擅⾃變更頻 率、加⼤功率或變更原設計之特性及功能。 低功率射頻器材之使⽤不得影響⾶航安全及⼲擾合法
通信；經發現有⼲擾現象時，應 ⽴即停⽤，並改善⾄無⼲擾時⽅得繼續使⽤。 前述合法通信，指依電信管理法規定作業之
無線電通信。 低功率射頻器材須忍受合法通信或⼯業、科學及醫療⽤電波輻射性電機設備之⼲擾。 應避免影響附近雷達系
統之操作。
46 ANATEL
Este equipamento não tem direito à proteção contra interferência prejudicial e não pode causar interferência em
sistemas devidamente autorizados. Para maiores informações, consulte o site da ANATEL –
http://www.anatel.gov.br
Company Information
Company name Arduino S.r.l.
Address Via Andrea Appiani 25, 20900 Monza (Italy)
Documentation Reference
| No. Reference     | Link                               |     |
| ----------------- | ---------------------------------- | --- |
| 1 Arduino App Lab | https://www.arduino.cc/en/software |     |
2 Arduino UNO Q Documentation https://docs.arduino.cc/hardware/uno-q/
| 3 Project Hub       | https://projecthub.arduino.cc/     |                      |
| ------------------- | ---------------------------------- | -------------------- |
| 4 Library Reference | https://docs.arduino.cc/libraries/ |                      |
| 5 Arduino Store     | https://store.arduino.cc/          |                      |
| 108 / 109           | Arduino® UNO Q                     | Modified: 26/06/2026 |

Arduino® UNO Q
Document Revision History
Date Revision Changes
17/06/2026 13 Display output clarification (USB-C and JMEDIA)
16/06/2026 12 Add Safety information section
01/06/2026 11 Add RED radio equipment frequency band and transmit power information
16/05/2026 10 Pin description section updates
15/04/2026 9 Add Anatel Certification
24/03/2026 8 General documentation update
17/02/2026 7 Update VBAT description in Power Supply section and JMISC pin 60 note
10/02/2026 6 Translations in Chinese, Portuguese, Certification updates
19/01/2026 5 Add video output resolution specifications
Add hardware acceleration section (graphics APIs, video codecs, OpenCL support);
24/11/2025 4
remove incorrect default password reference
05/11/2025 3 Update operational information
27/10/2025 2 Mechanical drawing and RTC power detail update
01/10/2025 1 First release
109 / 109 Arduino® UNO Q Modified: 26/06/2026