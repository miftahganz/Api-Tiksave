# tiksave (Go SDK)

Zero-dependency Go client for [TikSave API](https://api.tiksave.web.id) (Go 1.21+).

## Install

```bash
go get github.com/miftahganz/Api-Tiksave/sdks/go
```

## Usage

```go
package main

import (
	"context"
	"fmt"
	tiksave "github.com/miftahganz/Api-Tiksave/sdks/go"
)

func main() {
	client := tiksave.NewClient("")
	res, err := client.UserPosts(context.Background(), "mrbeast", 10, "0")
	fmt.Println(res, err)
}
```
