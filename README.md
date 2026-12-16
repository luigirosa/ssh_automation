# ssh automation

Simple Python script to automate ssh commands.

## Usage

    python ssh_automation.py hosts.txt commands.txt [-p port] [--port port] [-k keyfile] [--key keyfile] [-t timeout] [--timeout timeout]

`-p --port` ssh port, default: 22

`-k --key` ssh private key file

`-t --timeout` connection and each wait timeout in seconds, default: 30


## hosts.txt

Format of the hosts file is

    192.168.1.10 admin password_for_host_1
    switch02.example.com operator password_for_host_2

## commands.txt

The command syntax is:
- `WST text` waits for the exact text.
- `WRX pattern` waits for a Python regular-expression match.
- `SND text` sends the text followed by Enter.
- `SLP milliseconds` pauses for the specified time.

Blank lines and lines beginning with # are ignored. 

Waits time out after 30 seconds by default; change this with, for example, --timeout 60. 

Add a final WST or WRX if you need to wait for the last command to complete before the connection closes.
