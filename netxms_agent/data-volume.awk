# HAOS stores app data on the host filesystem mounted at /mnt/data.
FILENAME == ARGV[1] && $5 == "/mnt/data" { host_device = $3 }
FILENAME == ARGV[2] && $5 == "/data" && $6 ~ /(^|,)rw(,|$)/ { app_device = $3 }
END {
    if (host_device != "" && host_device == app_device)
        print "/data"
}
