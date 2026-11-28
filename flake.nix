{
  description = "Gnosis shared-session rendezvous and encrypted relay";
  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
  outputs = {self, nixpkgs}: let
    system = "x86_64-linux";
    pkgs = import nixpkgs {inherit system;};
    python = pkgs.python3.withPackages (p: [p.aiohttp]);
    package = pkgs.writeShellApplication {
      name = "gnosis-server";
      runtimeInputs = [python];
      text = ''exec python3 ${./server.py} "$@"'';
    };
  in {
    packages.${system}.default = package;
    apps.${system}.default = {type="app";program="${package}/bin/gnosis-server";};
    checks.${system}.protocol = pkgs.runCommand "gnosis-server-protocol" {nativeBuildInputs=[python];} ''
      cp ${./server.py} server.py
      cp ${./test_server.py} test_server.py
      python3 -m unittest -v test_server
      touch "$out"
    '';
    nixosModules.default = {config, lib, pkgs, ...}: let cfg = config.services.gnosis-server; in {
      options.services.gnosis-server = {
        enable = lib.mkEnableOption "Gnosis shared-session rendezvous";
        package = lib.mkOption {type=lib.types.package;default=package;};
        port = lib.mkOption {type=lib.types.port;default=8766;};
        virtualHost = lib.mkOption {type=lib.types.str;default="git.neg-zero.com";};
      };
      config = lib.mkIf cfg.enable {
        systemd.services.gnosis-server = {
          wantedBy = ["multi-user.target"];
          after = ["network.target"];
          serviceConfig = {
            ExecStart = "${cfg.package}/bin/gnosis-server --port ${toString cfg.port}";
            DynamicUser = true;
            NoNewPrivileges = true;
            ProtectSystem = "strict";
            ProtectHome = true;
            PrivateTmp = true;
            MemoryMax = "512M";
            Restart = "on-failure";
          };
        };
        services.nginx.virtualHosts.${cfg.virtualHost}.locations."/gnosis-session/" = {
          proxyPass = "http://127.0.0.1:${toString cfg.port}/";
          proxyWebsockets = true;
          extraConfig = ''proxy_read_timeout 90s; proxy_send_timeout 90s;'';
        };
      };
    };
  };
}
